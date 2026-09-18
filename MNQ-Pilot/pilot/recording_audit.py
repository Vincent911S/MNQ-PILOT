"""Bounded, read-only structural evidence audit for existing recording journals."""
from __future__ import annotations

from contextlib import closing
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
import sqlite3
from typing import Literal

from .domain import Print
from .market_data import TradeEvent


SCHEMA_VERSION = 1
MAX_ROWS = 2_000_000
MAX_GROUPS = 1_000
MAX_EXAMPLES = 100
PROVENANCE_COLUMNS = (
    "contract_id", "connection_id", "sequence", "received_at", "provider", "schema_version"
)


class RecordingAuditError(ValueError):
    """A sanitized, fail-closed audit error."""


@dataclass(frozen=True)
class AuditLimits:
    max_rows: int = MAX_ROWS
    max_groups: int = MAX_GROUPS
    max_examples: int = MAX_EXAMPLES

    def __post_init__(self):
        for name, value in asdict(self).items():
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer")


@dataclass
class Anomaly:
    count: int = 0
    row_id_examples: list[int] = field(default_factory=list)

    def add(self, row_id: int, retain_example: bool) -> bool:
        self.count += 1
        if retain_example:
            self.row_id_examples.append(row_id)
            return True
        return False


@dataclass
class GroupEvidence:
    contract_id: str
    connection_id: str
    prints: int = 0
    first_sequence: int | None = None
    last_sequence: int | None = None
    min_event_time: str | None = None
    max_event_time: str | None = None
    min_received_time: str | None = None
    max_received_time: str | None = None
    min_receive_minus_event_seconds: float | None = None
    max_receive_minus_event_seconds: float | None = None
    unobserved_prefix: bool = False


AuditStatus = Literal["observed", "invalid", "unavailable", "incomplete"]


@dataclass
class AuditCounts:
    total_prints: int
    scanned_prints: int
    legacy_unknown_prints_scanned: int
    complete_valid_provenance_prints_scanned: int
    dangling_provenance_rows_whole_snapshot: int
    groups_scanned: int
    unprocessed_valid_rows_at_group_limit: int


@dataclass
class AuditReport:
    schema_version: int
    status: AuditStatus
    evidence_scope: Literal["persisted_prints"]
    provider_delivery_completeness: Literal["unverified"]
    receipt_sequence_basis: Literal["local_receipt_order"]
    controls_trading: bool
    scan_complete: bool
    limits: AuditLimits
    counts: AuditCounts
    anomalies_scanned: dict[str, Anomaly]
    observations_scanned: dict[str, Anomaly]
    groups: list[GroupEvidence]
    notes: list[str]


def _columns(db: sqlite3.Connection, table: str) -> set[str]:
    return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


def _primary_key(db: sqlite3.Connection, table: str) -> tuple[str, ...]:
    return tuple(row[1] for row in sorted(db.execute(f"PRAGMA table_info({table})"), key=lambda row: row[5]) if row[5])


def _declared_type(db: sqlite3.Connection, table: str, column: str) -> str | None:
    for row in db.execute(f"PRAGMA table_info({table})"):
        if row[1] == column:
            return str(row[2]).strip().upper()
    return None


def _require_schema(db: sqlite3.Connection) -> bool:
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    required_prints = {"id", "timestamp", "price", "volume", "side"}
    if ("prints" not in tables or not required_prints.issubset(_columns(db, "prints"))
            or _primary_key(db, "prints") != ("id",)
            or _declared_type(db, "prints", "id") != "INTEGER"):
        raise RecordingAuditError("Recording database has an unsupported prints schema")
    if "print_provenance" not in tables:
        return False
    required_provenance = {"print_id", *PROVENANCE_COLUMNS}
    if (not required_provenance.issubset(_columns(db, "print_provenance"))
            or _primary_key(db, "print_provenance") != ("print_id",)
            or _declared_type(db, "print_provenance", "print_id") != "INTEGER"):
        raise RecordingAuditError("Recording database has an unsupported provenance schema")
    return True


def _iso_min(current: str | None, value: datetime) -> str:
    encoded = value.isoformat()
    return encoded if current is None or encoded < current else current


def _iso_max(current: str | None, value: datetime) -> str:
    encoded = value.isoformat()
    return encoded if current is None or encoded > current else current


def audit_recording(path: str | Path, limits: AuditLimits = AuditLimits()) -> dict:
    """Inspect a SQLite recording without migrating or writing it.

    A quiescent database or consistent SQLite backup is recommended when the
    source may otherwise have an active writer.
    """
    source = Path(path).resolve()
    uri = source.as_uri() + "?mode=ro"
    try:
        with closing(sqlite3.connect(uri, uri=True)) as db:
            db.execute("BEGIN")
            has_provenance = _require_schema(db)
            total_prints = int(db.execute("SELECT COUNT(*) FROM prints").fetchone()[0])
            dangling = 0
            if has_provenance:
                dangling = int(db.execute("""SELECT COUNT(*) FROM print_provenance p
                    LEFT JOIN prints t ON t.id=p.print_id WHERE t.id IS NULL""").fetchone()[0])

            anomalies = {name: Anomaly() for name in (
                "invalid_print", "incomplete_provenance", "invalid_provenance",
                "sequence_duplicate", "sequence_regression",
                "timestamp_regression", "obsolete_connection_reappearance",
                "connection_across_contracts",
            )}
            observations = {name: Anomaly() for name in (
                "local_receipt_forward_hole", "receive_before_event"
            )}
            examples_left = limits.max_examples
            def record(target: Anomaly, row_id: int) -> None:
                nonlocal examples_left
                if target.add(row_id, type(row_id) is int and examples_left > 0):
                    examples_left -= 1
            groups: dict[tuple[str, str], GroupEvidence] = {}
            connection_max: dict[str, int] = {}
            connection_contract: dict[str, str] = {}
            seen_connections: set[str] = set()
            active_connection: str | None = None
            previous_event_time: datetime | None = None
            scanned = legacy_unknown = unprocessed_group_limit = 0
            scan_complete = True
            query = "SELECT id,timestamp,price,volume,side,NULL,NULL,NULL,NULL,NULL,NULL,NULL FROM prints ORDER BY id"
            if has_provenance:
                query = """SELECT t.id,t.timestamp,t.price,t.volume,t.side,p.print_id,p.contract_id,p.connection_id,
                    p.sequence,p.received_at,p.provider,p.schema_version FROM prints t
                    LEFT JOIN print_provenance p ON p.print_id=t.id ORDER BY t.id"""
            cursor = db.execute(query)
            while True:
                batch = cursor.fetchmany(min(1000, limits.max_rows - scanned + 1))
                if not batch:
                    break
                for row in batch:
                    if scanned >= limits.max_rows:
                        scan_complete = False
                        break
                    row_id, timestamp, price, volume, side, provenance_row_id, *provenance = row
                    scanned += 1
                    try:
                        if type(row_id) is not int or type(volume) is not int or type(side) is not int:
                            raise ValueError("Invalid persisted print types")
                        print_value = Print(timestamp, price, volume, side)
                    except (TypeError, ValueError, OverflowError):
                        record(anomalies["invalid_print"], row_id)
                        continue
                    if provenance_row_id is None:
                        legacy_unknown += 1
                        continue
                    if any(value is None for value in provenance):
                        record(anomalies["incomplete_provenance"], row_id)
                        continue
                    contract, connection, sequence, received, provider, version = provenance
                    try:
                        if type(version) is not int:
                            raise ValueError("Invalid persisted schema version type")
                        event = TradeEvent(contract, connection, sequence, received,
                                           print_value.timestamp, print_value.price,
                                           print_value.volume, print_value.side,
                                           provider=provider, schema_version=version)
                    except (TypeError, ValueError, OverflowError):
                        record(anomalies["invalid_provenance"], row_id)
                        continue
                    key = (event.contract_id, event.connection_id)
                    if key not in groups:
                        if len(groups) >= limits.max_groups:
                            unprocessed_group_limit += 1
                            scan_complete = False
                            break
                        groups[key] = GroupEvidence(*key)
                    group = groups[key]
                    group.prints += 1
                    group.first_sequence = event.sequence if group.first_sequence is None else group.first_sequence
                    group.last_sequence = event.sequence
                    group.unobserved_prefix = group.unobserved_prefix or group.prints == 1 and event.sequence > 1
                    group.min_event_time = _iso_min(group.min_event_time, event.timestamp)
                    group.max_event_time = _iso_max(group.max_event_time, event.timestamp)
                    group.min_received_time = _iso_min(group.min_received_time, event.received_at)
                    group.max_received_time = _iso_max(group.max_received_time, event.received_at)
                    skew = (event.received_at - event.timestamp).total_seconds()
                    group.min_receive_minus_event_seconds = skew if group.min_receive_minus_event_seconds is None else min(group.min_receive_minus_event_seconds, skew)
                    group.max_receive_minus_event_seconds = skew if group.max_receive_minus_event_seconds is None else max(group.max_receive_minus_event_seconds, skew)
                    if skew < 0:
                        record(observations["receive_before_event"], row_id)
                    maximum = connection_max.get(event.connection_id)
                    if maximum is not None:
                        if event.sequence == maximum:
                            record(anomalies["sequence_duplicate"], row_id)
                        elif event.sequence < maximum:
                            record(anomalies["sequence_regression"], row_id)
                        elif event.sequence > maximum + 1:
                            record(observations["local_receipt_forward_hole"], row_id)
                    connection_max[event.connection_id] = max(event.sequence, maximum or 0)
                    prior_contract = connection_contract.setdefault(event.connection_id, event.contract_id)
                    if prior_contract != event.contract_id:
                        record(anomalies["connection_across_contracts"], row_id)
                    if event.connection_id != active_connection:
                        if event.connection_id in seen_connections:
                            record(anomalies["obsolete_connection_reappearance"], row_id)
                        seen_connections.add(event.connection_id)
                        active_connection = event.connection_id
                    if previous_event_time is not None and event.timestamp < previous_event_time:
                        record(anomalies["timestamp_regression"], row_id)
                    previous_event_time = event.timestamp
                if not scan_complete:
                    break

            confirmed = dangling or any(value.count for value in anomalies.values())
            if not scan_complete:
                status = "incomplete"
            elif confirmed:
                status = "invalid"
            elif total_prints == 0 or legacy_unknown or not groups:
                status = "unavailable"
            else:
                status = "observed"
            report = AuditReport(
                schema_version=SCHEMA_VERSION,
                status=status,
                evidence_scope="persisted_prints",
                provider_delivery_completeness="unverified",
                receipt_sequence_basis="local_receipt_order",
                controls_trading=False,
                scan_complete=scan_complete,
                limits=limits,
                counts=AuditCounts(
                    total_prints=total_prints,
                    scanned_prints=scanned,
                    legacy_unknown_prints_scanned=legacy_unknown,
                    complete_valid_provenance_prints_scanned=sum(g.prints for g in groups.values()),
                    dangling_provenance_rows_whole_snapshot=dangling,
                    groups_scanned=len(groups),
                    unprocessed_valid_rows_at_group_limit=unprocessed_group_limit,
                ),
                anomalies_scanned=anomalies,
                observations_scanned=observations,
                groups=list(groups.values()),
                notes=[
                    "Observed means structurally valid persisted evidence, not provider completeness or trading readiness.",
                    "Persisted prints are not necessarily engine-applied inputs or decision-parity evidence.",
                    "A first local receipt sequence above 1 is an unobserved prefix, not proof of lost data.",
                    "Local receipt holes can include receipts rejected before journal insertion and do not prove provider packet loss.",
                ],
            )
            return asdict(report)
    except RecordingAuditError:
        raise
    except (sqlite3.Error, OSError) as exc:
        raise RecordingAuditError("Recording database is unavailable or malformed") from exc

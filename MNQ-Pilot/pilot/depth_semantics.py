"""Bounded offline comparison of depth-book semantics hypotheses."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
from typing import BinaryIO

from .depth_probe import _sanitize_depth


MAX_LINE_BYTES = 64 * 1024
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_OBSERVATIONS = 10_000
_HASH = re.compile(r"[0-9a-f]{64}\Z")
_CONTRACT_ID = re.compile(r"CON\.F\.US\.MNQ\.[HMUZ]\d{2}\Z", re.IGNORECASE)
_CONTRACT_NAME = re.compile(r"MNQ[HMUZ]\d{1,2}\Z", re.IGNORECASE)
_NORMAL_TERMINATIONS = frozenset(("max_events", "completed_duration"))


class SemanticsError(RuntimeError):
    """Expected failure whose message is a fixed, non-sensitive reason code."""


@dataclass(frozen=True)
class HypothesisStats:
    field: str
    mode: str
    status: str
    insert: int
    replace: int
    delete_existing: int
    delete_absent: int
    two_sided_steps: int
    crossed_steps: int
    best_bid_matches: int
    best_bid_mismatches: int
    best_ask_matches: int
    best_ask_mismatches: int
    notification_quantity_matches: int
    notification_quantity_mismatches: int
    ending_bid_levels: int
    ending_ask_levels: int


@dataclass(frozen=True)
class SemanticsReport:
    schema_version: int
    status: str
    ready: bool
    snapshot_completeness: str
    provider_continuity: str
    capture_sha256: str
    probe_source_sha256: str
    observations: int
    pre_ack_observations: int
    post_ack_observations: int
    sentinel_year_1_timestamps: int
    type_counts: dict[str, int]
    best_price_consistency_scope: str
    volume_absolute: HypothesisStats
    current_volume_absolute: HypothesisStats
    volume_additive_zero_delete: HypothesisStats

    def to_dict(self) -> dict:
        return asdict(self)


class _Book:
    def __init__(self, field: str, mode: str):
        self.field, self.mode = field, mode
        self.bids: dict[float, int] = {}
        self.asks: dict[float, int] = {}
        self.counts = {name: 0 for name in (
            "insert", "replace", "delete_existing", "delete_absent",
            "two_sided_steps", "crossed_steps", "best_bid_matches",
            "best_bid_mismatches", "best_ask_matches", "best_ask_mismatches",
            "notification_quantity_matches", "notification_quantity_mismatches",
        )}

    def apply(self, payload: dict) -> None:
        kind, price = payload["type"], float(payload["price"])
        if kind == 6:
            self.bids.clear()
            self.asks.clear()
        elif kind in (1, 2):
            book = self.asks if kind == 1 else self.bids
            quantity = payload[self.field]
            if quantity == 0:
                key = "delete_existing" if price in book else "delete_absent"
                self.counts[key] += 1
                book.pop(price, None)
            else:
                key = "replace" if price in book else "insert"
                self.counts[key] += 1
                book[price] = book.get(price, 0) + quantity if self.mode == "additive" else quantity
        elif kind in (9, 10):
            book = self.bids if kind == 9 else self.asks
            matches = bool(book) and price == (max(book) if kind == 9 else min(book))
            side = "bid" if kind == 9 else "ask"
            self.counts[f"best_{side}_{'matches' if matches else 'mismatches'}"] += 1
            quantity_matches = price in book and book[price] == payload["volume"]
            key = "notification_quantity_matches" if quantity_matches else "notification_quantity_mismatches"
            self.counts[key] += 1
        else:
            return
        if kind in (1, 2, 6) and self.bids and self.asks:
            self.counts["two_sided_steps"] += 1
            if max(self.bids) > min(self.asks):
                self.counts["crossed_steps"] += 1

    def stats(self) -> HypothesisStats:
        return HypothesisStats(
            field=self.field, mode=self.mode,
            status="hypothetical_not_provider_certified",
            **self.counts,
            ending_bid_levels=len(self.bids), ending_ask_levels=len(self.asks),
        )


def _fail(reason: str) -> None:
    raise SemanticsError(reason)


def _line(handle: BinaryIO, digest, state: dict) -> dict | None:
    try:
        raw = handle.readline(MAX_LINE_BYTES + 1)
    except OSError:
        _fail("capture_read_failed")
    if not raw:
        return None
    state["bytes"] += len(raw)
    if state["bytes"] > MAX_FILE_BYTES:
        _fail("file_limit")
    if len(raw) > MAX_LINE_BYTES or not raw.endswith(b"\n") and len(raw) == MAX_LINE_BYTES + 1:
        _fail("line_limit")
    digest.update(raw)
    try:
        def unique(pairs):
            value = {}
            for key, item in pairs:
                if key in value:
                    _fail("duplicate_json_key")
                value[key] = item
            return value
        value = json.loads(raw, object_pairs_hook=unique)
    except (UnicodeDecodeError, json.JSONDecodeError):
        _fail("invalid_json")
    if not isinstance(value, dict):
        _fail("invalid_record")
    return value


def _utc(value, reason: str) -> datetime:
    if not isinstance(value, str) or len(value) > 64:
        _fail(reason)
    try:
        result = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except (ValueError, OverflowError):
        _fail(reason)
    if result.tzinfo is None or result.utcoffset() is None:
        _fail(reason)
    return result.astimezone(timezone.utc)


def _identity(row: dict, meta: dict) -> None:
    if (type(row.get("schema_version")) is not int or row["schema_version"] != 1
            or row.get("provider") != "projectx"
            or row.get("run_id") != meta["run_id"]
            or row.get("connection_id") != meta["connection_id"]):
        _fail("identity_mismatch")


def _validate_numeric(payload: dict, tick: float) -> None:
    kind = payload["type"]
    if kind in (1, 2, 5, 9, 10):
        for field in ("volume", "currentVolume"):
            value = payload[field]
            if type(value) is not int or value < 0:
                _fail("invalid_numeric_evidence")
    if kind in (1, 2, 5, 9, 10):
        price = payload["price"]
        if price <= 0 or not math.isclose(price / tick, round(price / tick), rel_tol=0.0, abs_tol=1e-9):
            _fail("invalid_numeric_evidence")


def analyze_capture(capture: str | Path) -> SemanticsReport:
    digest, state = hashlib.sha256(), {"bytes": 0}
    try:
        handle = Path(capture).open("rb")
    except OSError:
        _fail("capture_unavailable")
    with handle:
        meta = _line(handle, digest, state)
        if meta is None or meta.get("record_type") != "metadata":
            _fail("missing_metadata")
        if (type(meta.get("schema_version")) is not int or meta["schema_version"] != 1
                or meta.get("provider") != "projectx"):
            _fail("unsupported_metadata")
        run_id, connection_id = meta.get("run_id"), meta.get("connection_id")
        contract = meta.get("contract")
        probe_hash = meta.get("probe_source_sha256")
        if (not isinstance(run_id, str) or not run_id or not isinstance(connection_id, str)
                or not connection_id or not isinstance(contract, dict)
                or set(contract) != {"id", "name", "tick_size"}
                or not isinstance(contract["id"], str) or not _CONTRACT_ID.fullmatch(contract["id"])
                or not isinstance(contract["name"], str) or not _CONTRACT_NAME.fullmatch(contract["name"])
                or type(contract["tick_size"]) not in (int, float)
                or not math.isfinite(contract["tick_size"]) or contract["tick_size"] != 0.25
                or type(meta.get("max_total_observations")) is not int
                or not 1 <= meta["max_total_observations"] <= MAX_OBSERVATIONS
                or not isinstance(probe_hash, str) or not _HASH.fullmatch(probe_hash)):
            _fail("invalid_metadata")

        books = (_Book("volume", "absolute"), _Book("currentVolume", "absolute"),
                 _Book("volume", "additive"))
        observations = pre = post = sentinel = 0
        types: dict[str, int] = {}
        last_received = None
        seen_post = False
        summary = None
        while True:
            row = _line(handle, digest, state)
            if row is None:
                break
            kind = row.get("record_type")
            if kind == "summary":
                summary = row
                if _line(handle, digest, state) is not None:
                    _fail("trailing_records")
                break
            if kind != "depth_observation":
                _fail("unexpected_record")
            observations += 1
            if observations > MAX_OBSERVATIONS:
                _fail("observation_limit")
            _identity(row, meta)
            if (row.get("contract") != contract or type(row.get("receipt_sequence")) is not int
                    or row["receipt_sequence"] != observations):
                _fail("observation_identity_or_sequence")
            phase = row.get("subscription_phase")
            if phase == "pre_ack" and not seen_post:
                pre += 1
            elif phase == "post_ack":
                seen_post = True
                post += 1
            else:
                _fail("invalid_phase_order")
            received = _utc(row.get("received_at"), "invalid_receive_time")
            if last_received is not None and received < last_received:
                _fail("receive_time_regression")
            last_received = received
            payload = row.get("payload")
            try:
                clean = _sanitize_depth(payload)
            except (ValueError, TypeError, OverflowError):
                _fail("invalid_payload")
            if set(payload) != set(clean) or any(payload[key] != clean[key] for key in clean if key != "timestamp"):
                _fail("noncanonical_payload")
            _validate_numeric(clean, float(contract["tick_size"]))
            event_type = clean["type"]
            types[str(event_type)] = types.get(str(event_type), 0) + 1
            if _utc(clean["timestamp"], "invalid_payload").year == 1:
                sentinel += 1
            for book in books:
                book.apply(clean)

        if summary is None:
            _fail("missing_summary")
        _identity(summary, meta)
        counts = summary.get("counts")
        if (summary.get("ack_received") is not True
                or summary.get("termination_reason") not in _NORMAL_TERMINATIONS):
            _fail("abnormal_termination")
        required_counts = ("accepted", "invalid", "foreign", "pre_ack")
        if (not isinstance(counts, dict)
                or any(type(counts.get(key)) is not int for key in required_counts)
                or counts.get("accepted") != observations or counts.get("invalid") != 0
                or counts.get("foreign") != 0 or counts.get("pre_ack") != pre
                or type(summary.get("total_observations")) is not int
                or summary.get("total_observations") != observations):
            _fail("summary_mismatch")
        if post == 0:
            _fail("missing_post_ack_observations")
        if (observations > meta["max_total_observations"] or
                (summary["termination_reason"] == "max_events" and
                 observations != meta["max_total_observations"])):
            _fail("capture_limit_mismatch")

    return SemanticsReport(
        schema_version=1, status="hypothetical_not_provider_certified", ready=False,
        snapshot_completeness="unknown", provider_continuity="unknown",
        capture_sha256=digest.hexdigest(), probe_source_sha256=probe_hash,
        observations=observations, pre_ack_observations=pre,
        post_ack_observations=post, sentinel_year_1_timestamps=sentinel,
        type_counts=dict(sorted(types.items(), key=lambda item: int(item[0]))),
        best_price_consistency_scope="price_only_cannot_validate_quantity_semantics",
        volume_absolute=books[0].stats(), current_volume_absolute=books[1].stats(),
        volume_additive_zero_delete=books[2].stats(),
    )


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Analyze a sanitized depth capture offline")
    parser.add_argument("--capture", required=True)
    args = parser.parse_args(argv)
    try:
        output = {"ok": True, "report": analyze_capture(args.capture).to_dict()}
        code = 0
    except SemanticsError as error:
        output, code = {"ok": False, "reason": str(error)}, 2
    except Exception:
        output, code = {"ok": False, "reason": "internal_error"}, 2
    print(json.dumps(output, sort_keys=True, separators=(",", ":")))
    return code


if __name__ == "__main__":
    raise SystemExit(main())

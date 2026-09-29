"""Immutable, offline evidence storage for research experiments.

This database is deliberately separate from the application's runtime database.
It records observations before outcomes and retains successful and failed runs.
"""

from __future__ import annotations

import hashlib
import json
import math
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator, Mapping


APPLICATION_ID = "mnq-pilot-research-evidence"
SCHEMA_VERSION = 1


class EvidenceError(ValueError):
    """Raised when evidence would violate identity or immutability rules."""


def canonical_json(value: Any) -> str:
    """Return deterministic strict JSON, rejecting NaN and unsupported values."""

    try:
        return json.dumps(
            value,
            allow_nan=False,
            ensure_ascii=False,
            separators=(",", ":"),
            sort_keys=True,
        )
    except (TypeError, ValueError) as exc:
        raise EvidenceError(f"value is not strict JSON: {exc}") from exc


def content_hash(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


class EvidenceStore:
    """Own an append-oriented SQLite evidence database.

    Connections are explicitly owned and must be closed.  The context-manager
    form is preferred so Windows can remove temporary databases immediately.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._connection = sqlite3.connect(self.path, isolation_level=None, timeout=10)
        self._connection.row_factory = sqlite3.Row
        try:
            self._connection.execute("PRAGMA foreign_keys = ON")
            self._connection.execute("PRAGMA busy_timeout = 10000")
            self._initialize()
        except BaseException:
            self._connection.close()
            raise

    def __enter__(self) -> "EvidenceStore":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def close(self) -> None:
        connection = getattr(self, "_connection", None)
        if connection is not None:
            self._connection = None  # type: ignore[assignment]
            connection.close()

    @property
    def _db(self) -> sqlite3.Connection:
        if self._connection is None:
            raise EvidenceError("evidence store is closed")
        return self._connection

    def _initialize(self) -> None:
        db = self._connection
        existing = {
            row[0]
            for row in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
            )
        }
        if existing and "evidence_metadata" not in existing:
            raise EvidenceError("database is not owned by the research evidence store")
        if existing:
            metadata = dict(db.execute("SELECT key, value FROM evidence_metadata"))
            if metadata != {
                "application_id": APPLICATION_ID,
                "schema_version": str(SCHEMA_VERSION),
            }:
                raise EvidenceError("research evidence database owner or schema version mismatch")
            expected = {
                "evidence_metadata",
                "experiments",
                "runs",
                "run_events",
                "candidates",
                "outcomes",
                "holdouts",
                "holdout_consumptions",
            }
            if existing != expected:
                raise EvidenceError("research evidence database schema is incomplete or unexpected")
            return
        schema = (
                """
                CREATE TABLE IF NOT EXISTS evidence_metadata (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS experiments (
                    experiment_id TEXT PRIMARY KEY,
                    definition_json TEXT NOT NULL UNIQUE
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id),
                    dataset_manifest_json TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS run_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    kind TEXT NOT NULL CHECK(kind IN ('run_started', 'run_succeeded', 'run_failed')),
                    payload_json TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS candidates (
                    run_id TEXT NOT NULL REFERENCES runs(run_id),
                    candidate_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (run_id, candidate_id)
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS outcomes (
                    run_id TEXT NOT NULL,
                    candidate_id TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    PRIMARY KEY (run_id, candidate_id, mode),
                    FOREIGN KEY (run_id, candidate_id)
                        REFERENCES candidates(run_id, candidate_id)
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS holdouts (
                    name TEXT PRIMARY KEY,
                    reservation_id TEXT NOT NULL UNIQUE,
                    definition_json TEXT NOT NULL
                )
                """,
                """
                CREATE TABLE IF NOT EXISTS holdout_consumptions (
                    name TEXT PRIMARY KEY REFERENCES holdouts(name),
                    experiment_id TEXT NOT NULL REFERENCES experiments(experiment_id)
                )
                """,
        )
        with self._write():
            for statement in schema:
                db.execute(statement)
            metadata = dict(db.execute("SELECT key, value FROM evidence_metadata"))
            if not metadata:
                db.executemany(
                    "INSERT INTO evidence_metadata(key, value) VALUES (?, ?)",
                    (("application_id", APPLICATION_ID), ("schema_version", str(SCHEMA_VERSION))),
                )

    @contextmanager
    def _write(self) -> Iterator[None]:
        db = self._db
        db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            db.rollback()
            raise
        else:
            db.commit()

    @contextmanager
    def _read(self) -> Iterator[None]:
        db = self._db
        db.execute("BEGIN")
        try:
            yield
        except BaseException:
            db.rollback()
            raise
        else:
            db.commit()

    def register_experiment(self, definition: Mapping[str, Any]) -> str:
        encoded = canonical_json(definition)
        experiment_id = hashlib.sha256(encoded.encode("utf-8")).hexdigest()
        with self._write():
            row = self._db.execute(
                "SELECT definition_json FROM experiments WHERE experiment_id = ?",
                (experiment_id,),
            ).fetchone()
            if row is not None and row[0] != encoded:
                raise EvidenceError("experiment identity collision")
            self._db.execute(
                "INSERT OR IGNORE INTO experiments(experiment_id, definition_json) VALUES (?, ?)",
                (experiment_id, encoded),
            )
        return experiment_id

    def start_run(self, experiment_id: str, dataset_manifest: Mapping[str, Any]) -> str:
        manifest = canonical_json(dataset_manifest)
        run_id = str(uuid.uuid4())
        with self._write():
            if self._db.execute(
                "SELECT 1 FROM experiments WHERE experiment_id = ?", (experiment_id,)
            ).fetchone() is None:
                raise EvidenceError("unknown experiment")
            self._db.execute(
                "INSERT INTO runs(run_id, experiment_id, dataset_manifest_json) VALUES (?, ?, ?)",
                (run_id, experiment_id, manifest),
            )
            self._db.execute(
                "INSERT INTO run_events(run_id, kind, payload_json) VALUES (?, 'run_started', ?)",
                (run_id, canonical_json({"dataset_manifest_hash": content_hash(dataset_manifest)})),
            )
        return run_id

    def _running(self, run_id: str) -> None:
        row = self._db.execute("SELECT 1 FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        if row is None:
            raise EvidenceError("unknown run")
        if self._db.execute(
            "SELECT 1 FROM run_events WHERE run_id = ? "
            "AND kind IN ('run_succeeded', 'run_failed')",
            (run_id,),
        ).fetchone() is not None:
            raise EvidenceError("completed runs are immutable")

    def append_candidate(self, run_id: str, candidate_id: str, payload: Mapping[str, Any]) -> None:
        if not isinstance(candidate_id, str) or not candidate_id:
            raise EvidenceError("candidate_id must be a non-empty string")
        encoded = canonical_json(payload)
        with self._write():
            self._running(run_id)
            row = self._db.execute(
                "SELECT payload_json FROM candidates WHERE run_id = ? AND candidate_id = ?",
                (run_id, candidate_id),
            ).fetchone()
            if row is not None:
                if row[0] == encoded:
                    return
                raise EvidenceError("candidate already exists with different evidence")
            self._db.execute(
                "INSERT INTO candidates(run_id, candidate_id, payload_json) VALUES (?, ?, ?)",
                (run_id, candidate_id, encoded),
            )

    def append_outcome(
        self,
        run_id: str,
        candidate_id: str,
        mode: str,
        payload: Mapping[str, Any],
    ) -> None:
        if not isinstance(mode, str) or not mode:
            raise EvidenceError("mode must be a non-empty string")
        encoded = canonical_json(payload)
        with self._write():
            self._running(run_id)
            if self._db.execute(
                "SELECT 1 FROM candidates WHERE run_id = ? AND candidate_id = ?",
                (run_id, candidate_id),
            ).fetchone() is None:
                raise EvidenceError("outcome requires an existing candidate observation")
            row = self._db.execute(
                "SELECT payload_json FROM outcomes "
                "WHERE run_id = ? AND candidate_id = ? AND mode = ?",
                (run_id, candidate_id, mode),
            ).fetchone()
            if row is not None:
                if row[0] == encoded:
                    return
                raise EvidenceError("outcome already exists with different evidence")
            self._db.execute(
                "INSERT INTO outcomes(run_id, candidate_id, mode, payload_json) VALUES (?, ?, ?, ?)",
                (run_id, candidate_id, mode, encoded),
            )

    def finish_run(self, run_id: str, status: str, payload: Mapping[str, Any]) -> None:
        normalized = {"succeeded": "success", "failed": "failure"}.get(status, status)
        if normalized not in {"success", "failure"}:
            raise EvidenceError("run status must be success or failure")
        encoded = canonical_json(payload)
        event = "run_succeeded" if normalized == "success" else "run_failed"
        with self._write():
            self._running(run_id)
            self._db.execute(
                "INSERT INTO run_events(run_id, kind, payload_json) VALUES (?, ?, ?)",
                (run_id, event, encoded),
            )

    def freeze_holdout(self, name: str, definition: Mapping[str, Any]) -> None:
        """Freeze a dataset interval and its already-selected model policy.

        Required keys are ``dataset_sha256``, ``start``, ``end``, ``model`` and
        ``threshold``.  Dataset/range identity is unique across names, preventing
        a consumed holdout from being registered again under an alias.
        """

        if not isinstance(name, str) or not name:
            raise EvidenceError("holdout name must be a non-empty string")
        required = {"dataset_sha256", "start", "end", "model", "threshold"}
        if not required.issubset(definition):
            raise EvidenceError(
                "holdout requires dataset_sha256, start, end, model, and threshold"
            )
        dataset_sha256 = definition["dataset_sha256"]
        if (
            not isinstance(dataset_sha256, str)
            or len(dataset_sha256) != 64
            or any(character not in "0123456789abcdef" for character in dataset_sha256.lower())
        ):
            raise EvidenceError("holdout dataset_sha256 must be a SHA-256 hex digest")
        try:
            threshold = float(definition["threshold"])
        except (TypeError, ValueError) as exc:
            raise EvidenceError("holdout threshold must be finite and between zero and one") from exc
        if not math.isfinite(threshold) or not 0 <= threshold <= 1:
            raise EvidenceError("holdout threshold must be finite and between zero and one")
        canonical_json(definition["model"])
        try:
            start = datetime.fromisoformat(str(definition["start"]).replace("Z", "+00:00"))
            end = datetime.fromisoformat(str(definition["end"]).replace("Z", "+00:00"))
        except ValueError as exc:
            raise EvidenceError("holdout start and end must be ISO timestamps") from exc
        if (
            start.tzinfo is None
            or start.utcoffset() is None
            or end.tzinfo is None
            or end.utcoffset() is None
            or start >= end
        ):
            raise EvidenceError("holdout interval must be timezone-aware and nonempty")
        reservation = {
            "dataset_sha256": dataset_sha256.lower(),
            "start": start.astimezone(timezone.utc).isoformat(),
            "end": end.astimezone(timezone.utc).isoformat(),
        }
        reservation_id = content_hash(reservation)
        encoded = canonical_json(definition)
        with self._write():
            row = self._db.execute(
                "SELECT reservation_id, definition_json FROM holdouts WHERE name = ?", (name,)
            ).fetchone()
            if row is not None:
                if row[0] == reservation_id and row[1] == encoded:
                    return
                raise EvidenceError("frozen holdout definition cannot be changed")
            for existing_json, in self._db.execute("SELECT definition_json FROM holdouts"):
                existing = json.loads(existing_json)
                if str(existing["dataset_sha256"]).lower() != dataset_sha256.lower():
                    continue
                existing_start = datetime.fromisoformat(
                    str(existing["start"]).replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                existing_end = datetime.fromisoformat(
                    str(existing["end"]).replace("Z", "+00:00")
                ).astimezone(timezone.utc)
                if start.astimezone(timezone.utc) < existing_end and existing_start < end.astimezone(
                    timezone.utc
                ):
                    raise EvidenceError(
                        "this dataset interval overlaps another frozen holdout"
                    )
            try:
                self._db.execute(
                    "INSERT INTO holdouts(name, reservation_id, definition_json) VALUES (?, ?, ?)",
                    (name, reservation_id, encoded),
                )
            except sqlite3.IntegrityError as exc:
                raise EvidenceError(
                    "this dataset and interval is already frozen under another holdout name"
                ) from exc

    def consume_holdout(
        self,
        name: str,
        experiment_id: str,
        *,
        expected_model: Mapping[str, Any] | None = None,
        expected_threshold: float | None = None,
    ) -> dict[str, Any]:
        with self._write():
            if self._db.execute(
                "SELECT 1 FROM experiments WHERE experiment_id = ?", (experiment_id,)
            ).fetchone() is None:
                raise EvidenceError("unknown experiment")
            row = self._db.execute(
                "SELECT definition_json FROM holdouts WHERE name = ?",
                (name,),
            ).fetchone()
            if row is None:
                raise EvidenceError("holdout must be frozen before it is consumed")
            if self._db.execute(
                "SELECT 1 FROM holdout_consumptions WHERE name = ?", (name,)
            ).fetchone() is not None:
                raise EvidenceError("holdout has already been consumed in this evidence store")
            definition = json.loads(row[0])
            if expected_model is not None and canonical_json(expected_model) != canonical_json(
                definition["model"]
            ):
                raise EvidenceError("model does not match the frozen holdout")
            if expected_threshold is not None and float(expected_threshold) != float(
                definition["threshold"]
            ):
                raise EvidenceError("threshold does not match the frozen holdout")
            self._db.execute(
                "INSERT INTO holdout_consumptions(name, experiment_id) VALUES (?, ?)",
                (name, experiment_id),
            )
            return definition

    def read_run(self, run_id: str) -> dict[str, Any]:
        with self._read():
            run = self._db.execute(
                "SELECT r.run_id, r.experiment_id, r.dataset_manifest_json, "
                "e.definition_json FROM runs r JOIN experiments e USING(experiment_id) "
                "WHERE r.run_id = ?",
                (run_id,),
            ).fetchone()
            if run is None:
                raise EvidenceError("unknown run")
            candidates = list(
                self._db.execute(
                    "SELECT candidate_id, payload_json FROM candidates "
                    "WHERE run_id = ? ORDER BY candidate_id",
                    (run_id,),
                )
            )
            outcomes = list(
                self._db.execute(
                    "SELECT candidate_id, mode, payload_json FROM outcomes "
                    "WHERE run_id = ? ORDER BY candidate_id, mode",
                    (run_id,),
                )
            )
            events = list(
                self._db.execute(
                    "SELECT sequence, kind, payload_json FROM run_events "
                    "WHERE run_id = ? ORDER BY sequence",
                    (run_id,),
                )
            )
        return {
            "run_id": run["run_id"],
            "experiment_id": run["experiment_id"],
            "status": (
                "success"
                if events and events[-1]["kind"] == "run_succeeded"
                else "failure"
                if events and events[-1]["kind"] == "run_failed"
                else "running"
            ),
            "definition": json.loads(run["definition_json"]),
            "dataset_manifest": json.loads(run["dataset_manifest_json"]),
            "candidates": [
                {"candidate_id": row[0], "payload": json.loads(row[1])} for row in candidates
            ],
            "outcomes": [
                {"candidate_id": row[0], "mode": row[1], "payload": json.loads(row[2])}
                for row in outcomes
            ],
            "events": [
                {"sequence": row[0], "kind": row[1], "payload": json.loads(row[2])}
                for row in events
            ],
        }

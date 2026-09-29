import math
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path

from pilot.research_evidence import EvidenceError, EvidenceStore, canonical_json


class EvidenceStoreTests(unittest.TestCase):
    def setUp(self):
        handle = tempfile.NamedTemporaryFile(dir=Path(__file__).parent, suffix=".sqlite3", delete=False)
        handle.close()
        self.path = Path(handle.name)
        self.path.unlink()

    def tearDown(self):
        for suffix in ("", "-wal", "-shm"):
            target = Path(str(self.path) + suffix)
            if target.exists():
                target.unlink()

    def test_round_trip_is_immutable_and_order_is_canonical(self):
        definition = {"costs": {"commission": 1.2}, "hypothesis": "bounded"}
        manifest = {"parts": ["a", {"sha256": "abc"}]}
        candidate = {"features": {"nested": [1, {"value": 2}]}}
        with EvidenceStore(self.path) as store:
            first = store.register_experiment(definition)
            second = store.register_experiment(dict(reversed(list(definition.items()))))
            self.assertEqual(first, second)
            run = store.start_run(first, manifest)
            store.append_candidate(run, "candidate-1", candidate)
            candidate["features"]["nested"][1]["value"] = 99
            store.append_outcome(run, "candidate-1", "research_independent", {"net": 3.0})
            store.finish_run(run, "success", {"summary": "complete"})
            record = store.read_run(run)
            self.assertEqual(record["candidates"][0]["payload"]["features"]["nested"][1]["value"], 2)
            self.assertEqual([event["kind"] for event in record["events"]], ["run_started", "run_succeeded"])
            self.assertEqual(record["status"], "success")

    def test_duplicate_retries_are_idempotent_but_conflicts_fail(self):
        with EvidenceStore(self.path) as store:
            experiment = store.register_experiment({"name": "duplicate"})
            run = store.start_run(experiment, {"dataset": "synthetic"})
            store.append_candidate(run, "candidate", {"x": 1})
            store.append_candidate(run, "candidate", {"x": 1})
            with self.assertRaises(EvidenceError):
                store.append_candidate(run, "candidate", {"x": 2})
            store.append_outcome(run, "candidate", "shadow", {"net": 1})
            store.append_outcome(run, "candidate", "shadow", {"net": 1})
            with self.assertRaises(EvidenceError):
                store.append_outcome(run, "candidate", "shadow", {"net": -1})
            with self.assertRaises(EvidenceError):
                store.append_outcome(run, "missing", "shadow", {"net": 0})

    def test_failed_runs_are_retained_and_completed_runs_are_immutable(self):
        with EvidenceStore(self.path) as store:
            experiment = store.register_experiment({"name": "failure"})
            run = store.start_run(experiment, {"dataset": "synthetic"})
            store.append_candidate(run, "candidate", {"features": [1]})
            store.finish_run(run, "failed", {"error_type": "FitError"})
            record = store.read_run(run)
            self.assertEqual(record["status"], "failure")
            self.assertEqual(record["events"][-1]["payload"]["error_type"], "FitError")
            with self.assertRaises(EvidenceError):
                store.append_candidate(run, "later", {})
            with self.assertRaises(EvidenceError):
                store.append_outcome(run, "candidate", "shadow", {})
            with self.assertRaises(EvidenceError):
                store.finish_run(run, "failure", {})

    def test_holdout_is_frozen_and_consumed_once_across_experiments(self):
        definition = {
            "dataset_sha256": "a" * 64,
            "start": "2026-03-01T00:00:00Z",
            "end": "2026-04-01T00:00:00Z",
            "model": {"frozen": True},
            "threshold": 0.5,
        }
        with EvidenceStore(self.path) as store:
            one = store.register_experiment({"name": "one"})
            two = store.register_experiment({"name": "two"})
            store.freeze_holdout("final", definition)
            store.freeze_holdout("final", dict(reversed(list(definition.items()))))
            with self.assertRaises(EvidenceError):
                store.freeze_holdout("final", {**definition, "end": "2026-05-01T00:00:00Z"})
            self.assertEqual(store.consume_holdout("final", one), definition)
            with self.assertRaises(EvidenceError):
                store.consume_holdout("final", two)
            with self.assertRaises(EvidenceError):
                store.freeze_holdout("alias", definition)
            overlap = {
                **definition,
                "start": "2026-03-15T00:00:00Z",
                "end": "2026-04-15T00:00:00Z",
            }
            with self.assertRaisesRegex(EvidenceError, "overlaps"):
                store.freeze_holdout("shifted-alias", overlap)

    def test_strict_json_and_database_ownership(self):
        with self.assertRaises(EvidenceError):
            canonical_json({"bad": math.nan})
        foreign = self.path.with_name(self.path.stem + "-foreign.sqlite3")
        connection = sqlite3.connect(foreign)
        connection.execute("CREATE TABLE runtime_state(value TEXT)")
        connection.commit()
        connection.close()
        with self.assertRaises(EvidenceError):
            EvidenceStore(foreign)
        connection = sqlite3.connect(foreign)
        self.assertEqual(
            {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")},
            {"runtime_state"},
        )
        connection.close()
        foreign.unlink()

    def test_close_releases_database_for_windows_cleanup(self):
        store = EvidenceStore(self.path)
        store.close()
        self.path.unlink()
        self.assertFalse(self.path.exists())
        with self.assertRaises(EvidenceError):
            store.register_experiment({"name": "closed"})

    def test_separate_clients_serialize_identical_concurrent_append(self):
        with EvidenceStore(self.path) as store:
            experiment = store.register_experiment({"name": "concurrent"})
            run = store.start_run(experiment, {"dataset": "synthetic"})
        barrier = threading.Barrier(2)
        errors = []

        def append():
            try:
                with EvidenceStore(self.path) as client:
                    barrier.wait()
                    client.append_candidate(run, "candidate", {"features": [1, 2, 3]})
            except BaseException as exc:
                errors.append(exc)

        threads = [threading.Thread(target=append) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(5)
        self.assertFalse(any(thread.is_alive() for thread in threads))
        self.assertEqual(errors, [])
        with EvidenceStore(self.path) as store:
            self.assertEqual(len(store.read_run(run)["candidates"]), 1)


if __name__ == "__main__":
    unittest.main()

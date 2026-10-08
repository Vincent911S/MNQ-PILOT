from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest

from pilot.confluence_research import (ConfluenceRecord, ConfluenceResearchError,
                                       chronological_split, dataset_digest,
                                       load_dataset, run_research)


def observations(session_count=10, per_session=3):
    result = []
    start = datetime(2026, 1, 5, 0, 0, tzinfo=timezone.utc)
    for day in range(session_count):
        for offset in range(per_session):
            at = start + timedelta(days=day, minutes=offset * 5)
            x = -2.0 if (day + offset) % 2 else 2.0
            result.append({"record_type": "observation", "contract_id": "MNQH26",
                           "connection_id": f"connection-{day}", "timestamp": at.isoformat(),
                           "available_at": (at + timedelta(seconds=1)).isoformat(),
                           "label_end": (at + timedelta(minutes=1)).isoformat(),
                           "features": {"x": x, "optional": None if offset == 0 else x / 2,
                                        "gamma": None},
                           "target": x * 0.5, "provenance": {"archive": "synthetic-fixture"}})
    return result


def write_dataset(path, rows):
    metadata = {"record_type": "metadata", "schema_version": 1,
                "dataset_sha256": dataset_digest(rows), "source_status": "empirical",
                "source": {"kind": "test_fixture", "exposed": True}}
    path.write_text("\n".join(json.dumps(row, sort_keys=True) for row in [metadata] + rows) + "\n",
                    encoding="utf-8")


class ConfluenceResearchTests(unittest.TestCase):
    def test_contract_rejects_bad_digest_nonfinite_time_and_mixed_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.jsonl"
            rows = observations(5)
            write_dataset(path, rows)
            metadata, loaded, names = load_dataset(path)
            self.assertEqual(len(loaded), 15)
            self.assertEqual(names, ["gamma", "optional", "x"])
            self.assertEqual(metadata["source_status"], "empirical")
            bad = path.read_text(encoding="utf-8").replace(metadata["dataset_sha256"], "0" * 64, 1)
            path.write_text(bad, encoding="utf-8")
            with self.assertRaisesRegex(ConfluenceResearchError, "does not match"):
                load_dataset(path)
            rows = observations(5)
            rows[0]["features"]["x"] = float("nan")
            # json.dumps can emit NaN; strict dataset loading must reject it.
            with self.assertRaisesRegex(ConfluenceResearchError, "finite"):
                dataset_digest(rows)
            metadata = {"record_type": "metadata", "schema_version": 1,
                        "dataset_sha256": "0" * 64, "source_status": "empirical", "source": {}}
            path.write_text("\n".join(json.dumps(row) for row in [metadata] + rows), encoding="utf-8")
            with self.assertRaisesRegex(ConfluenceResearchError, "finite"):
                load_dataset(path)

    def test_split_purges_crossing_label_windows(self):
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        records = []
        for index in range(5):
            at = base + timedelta(days=index)
            end = at + timedelta(minutes=1)
            records.append(ConfluenceRecord("MNQ", "c", at, at, end, {"x": 1.0},
                                            1.0, {"source": "test"}, f"2026-01-0{index + 1}"))
        # With five sessions train occupies the first three.  Cross its final
        # label into validation to prove it is purged independently of assignment.
        crossing = records[2]
        records[2] = ConfluenceRecord(crossing.contract_id, crossing.connection_id,
                                      crossing.timestamp, crossing.available_at,
                                      records[3].available_at + timedelta(seconds=1),
                                      crossing.features, crossing.target, crossing.provenance,
                                      crossing.session)
        split = chronological_split(records, 5)
        self.assertEqual(split["purged"]["train"], 1)
        self.assertEqual(len(split["train"]), 2)

    def test_run_is_deterministic_bounded_train_only_and_retains_unavailable_feature(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.jsonl"
            write_dataset(source, observations())
            first = run_research(source, root / "first", max_trials=12, seed=11,
                                 minimum_sessions=5, holdout_registry_dir=root / "registry", commission_per_side_usd=0.75,
                                 slippage_per_side_usd=0.25)
            second = run_research(source, root / "second", max_trials=12, seed=11,
                                  minimum_sessions=5, holdout_registry_dir=root / "registry", commission_per_side_usd=0.75,
                                  slippage_per_side_usd=0.25)
            self.assertEqual(second["status"], "holdout_already_consumed")
            self.assertIsNone(second["holdout_comparison"])
            self.assertEqual(first["trials"], second["trials"])
            self.assertEqual(first["status"], "research_only")
            self.assertLessEqual(first["trial_summary"]["attempted"], 12)
            self.assertEqual(first["holdout_comparison"]["consumption_count"], 1)
            self.assertFalse(first["promotion_eligible"])
            self.assertTrue(any(t.get("status") == "excluded" and t.get("features") == ["gamma"]
                                for t in first["trials"]))
            model = json.loads((root / "first" / "model.json").read_text(encoding="utf-8"))
            self.assertEqual(model["status"], "research_shadow_only")
            self.assertEqual(model["model"]["scaler"]["means"][0], 0.0)
            self.assertEqual((root / "first" / "model.json").read_bytes(),
                             (root / "second" / "model.json").read_bytes())
            with self.assertRaises(FileExistsError):
                run_research(source, root / "first", max_trials=1, minimum_sessions=5)
            with self.assertRaises(ConfluenceResearchError):
                run_research(source, root / "too-many", max_trials=10_001, minimum_sessions=5)

    def test_small_dataset_is_preserved_as_insufficient_without_holdout_use(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.jsonl"
            write_dataset(source, observations(4))
            report = run_research(source, root / "run", max_trials=4, minimum_sessions=5)
            self.assertEqual(report["status"], "insufficient_data")
            self.assertIsNone(report["selection"])
            self.assertIsNone(report["holdout_comparison"])
            self.assertFalse((root / "run" / "model.json").exists())

    def test_time_identity_and_session_fail_closed(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.jsonl"
            mutations = [
                ("timestamp", "2026-01-05T00:00:00", "timezone-aware"),
                ("available_at", "2026-01-04T23:59:59+00:00", "before its event"),
                ("label_end", "2026-01-06T00:00:00+00:00", "crosses a futures session"),
            ]
            for field, value, reason in mutations:
                rows = observations(5)
                rows[0][field] = value
                write_dataset(path, rows)
                with self.assertRaisesRegex(ConfluenceResearchError, reason):
                    load_dataset(path)
            rows = observations(5)
            rows[1]["contract_id"] = "MNQM26"
            write_dataset(path, rows)
            with self.assertRaisesRegex(ConfluenceResearchError, "mixed contract"):
                load_dataset(path)
            rows = observations(5)
            rows.insert(0, dict(rows[0]))
            write_dataset(path, rows)
            with self.assertRaisesRegex(ConfluenceResearchError, "duplicate"):
                load_dataset(path)

    def test_holdout_changes_do_not_change_selection_or_train_scaling(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rows = observations()
            source = root / "input.jsonl"
            write_dataset(source, rows)
            first = run_research(source, root / "first", max_trials=12, minimum_sessions=5,
                                 holdout_registry_dir=root / "registry")
            for row in rows[-6:]:
                row["features"]["x"] = 10000.0
                row["features"]["optional"] = -10000.0
                row["target"] = 12345.0
            write_dataset(source, rows)
            second = run_research(source, root / "second", max_trials=12, minimum_sessions=5,
                                  holdout_registry_dir=root / "registry")
            self.assertEqual(first["trials"], second["trials"])
            self.assertEqual(first["selection"]["neural_trial_id"], second["selection"]["neural_trial_id"])
            a = json.loads((root / "first" / "model.json").read_text())
            b = json.loads((root / "second" / "model.json").read_text())
            self.assertEqual(a["model"], b["model"])
            from pilot.confluence_model import shadow_score
            self.assertEqual(shadow_score(a, {"x": 1})["threshold"], a["threshold"])

    def test_fit_failures_are_retained_without_holdout_consumption(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.jsonl"
            write_dataset(source, observations())
            with patch("pilot.confluence_research.train_mlp", side_effect=ValueError("synthetic fit failure")):
                report = run_research(source, root / "run", max_trials=12, minimum_sessions=5,
                                      holdout_registry_dir=root / "registry")
            failures = [t for t in report["trials"] if t["status"] == "failed"]
            self.assertTrue(failures)
            self.assertTrue(all(t["error"] == "synthetic fit failure" for t in failures))
            self.assertIsNone(report["holdout_comparison"])
            self.assertFalse((root / "registry").exists())
            self.assertEqual(len((root / "run" / "trials.jsonl").read_text().splitlines()), 12)

    def test_training_budget_exclusions_are_retained(self):
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.jsonl"
            write_dataset(source, observations())
            with patch("pilot.confluence_research.MAX_TRAINING_OPERATIONS", 1):
                report = run_research(source, root / "run", max_trials=12, minimum_sessions=5,
                                      holdout_registry_dir=root / "registry")
            self.assertEqual(len(report["trials"]), 12)
            self.assertTrue(all(t["status"] == "excluded" for t in report["trials"]))
            self.assertIsNone(report["holdout_comparison"])

    def test_concurrent_runs_cannot_both_consume_holdout(self):
        from concurrent.futures import ThreadPoolExecutor
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "input.jsonl"
            write_dataset(source, observations())
            with ThreadPoolExecutor(max_workers=2) as pool:
                futures = [pool.submit(run_research, source, root / f"run-{i}", max_trials=12,
                                       minimum_sessions=5, holdout_registry_dir=root / "registry")
                           for i in range(2)]
                reports = [f.result() for f in futures]
            self.assertEqual(sorted(r["status"] for r in reports),
                             ["holdout_already_consumed", "research_only"])
            self.assertEqual(len(list((root / "registry").glob("*.json"))), 1)


if __name__ == "__main__":
    unittest.main()

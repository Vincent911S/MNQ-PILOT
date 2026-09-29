import math
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from pilot import research
from pilot.research_evidence import EvidenceError, EvidenceStore
from pilot.research_validation import (
    FoldBoundaries,
    ValidationError,
    compare_shadow,
    evaluate_final_holdout,
    walk_forward,
)


BASE = datetime(2026, 1, 1, tzinfo=timezone.utc)


def row(candidate_id, hour, positive, *, duration_minutes=5, status="closed"):
    signal = 1.0 if positive else -1.0
    observed = BASE + timedelta(hours=hour)
    return {
        "candidate_id": candidate_id,
        "observed_at": observed,
        "outcome_end": observed + timedelta(minutes=duration_minutes),
        "features": [signal] * len(research.FEATURES),
        "net": 2.0 if positive else -1.0,
        "r_multiple": 1.0 if positive else -0.5,
        "status": status,
    }


def standard_rows():
    values = []
    for label, start in (("train", 1), ("validation", 11), ("test", 21)):
        for index in range(6):
            values.append(row(f"{label}-{index}", start + index * 0.4, index % 2 == 0))
    return values


def standard_fold(name="one"):
    return FoldBoundaries(
        name,
        BASE,
        BASE + timedelta(hours=10),
        BASE + timedelta(hours=10),
        BASE + timedelta(hours=20),
        BASE + timedelta(hours=20),
        BASE + timedelta(hours=30),
    )


class WalkForwardTests(unittest.TestCase):
    def test_walk_forward_reuses_existing_model_and_reports_distributions(self):
        result = walk_forward(
            standard_rows(), [standard_fold()], BASE + timedelta(hours=40), min_samples=2
        )
        report = result["folds"][0]
        self.assertEqual(report["partition_counts"]["train"], 6)
        self.assertGreaterEqual(report["partition_counts"]["selected_test"], 2)
        self.assertEqual(report["model"]["features"], research.FEATURES)
        self.assertEqual(report["test_selected"]["evaluation_unit"], "independent_candidate_outcomes")
        self.assertNotIn("account_equity", report["test_selected"])
        self.assertNotIn("account_drawdown", report["test_selected"])

    def test_horizon_crossing_and_embargo_rows_are_removed(self):
        values = standard_rows()
        values.append(row("crossing-train", 9, True, duration_minutes=120))
        values.append(row("embargo-validation", 10.75, True))
        values.append(row("crossing-validation", 19, True, duration_minutes=120))
        values.append(row("embargo-test", 20.75, True))
        values.append(row("crossing-test", 29, True, duration_minutes=120))
        result = walk_forward(
            values,
            [standard_fold()],
            BASE + timedelta(hours=40),
            embargo_seconds=3600,
            min_samples=2,
        )
        counts = result["folds"][0]["partition_counts"]
        self.assertEqual(counts["train"], 6)
        self.assertEqual(counts["validation"], 6)
        self.assertEqual(counts["test"], 6)

    def test_holdout_labels_are_not_validated_or_used_for_development(self):
        malformed_holdout = row("secret", 41, True, status="censored")
        malformed_holdout["features"][0] = math.nan
        result = walk_forward(
            [*standard_rows(), malformed_holdout],
            [standard_fold()],
            BASE + timedelta(hours=40),
            min_samples=2,
        )
        self.assertEqual(result["folds"][0]["partition_counts"]["test"], 6)

    def test_overlapping_test_folds_and_holdout_overlap_fail(self):
        overlapping = FoldBoundaries(
            "two",
            BASE + timedelta(hours=1),
            BASE + timedelta(hours=5),
            BASE + timedelta(hours=6),
            BASE + timedelta(hours=12),
            BASE + timedelta(hours=13),
            BASE + timedelta(hours=25),
        )
        with self.assertRaisesRegex(ValidationError, "test windows overlap"):
            walk_forward(
                standard_rows(),
                [standard_fold(), overlapping],
                BASE + timedelta(hours=40),
                min_samples=2,
            )
        with self.assertRaisesRegex(ValidationError, "frozen final holdout"):
            walk_forward(
                standard_rows(),
                [standard_fold()],
                BASE + timedelta(hours=25),
                min_samples=2,
            )

    def test_rejects_nonfinite_censored_and_single_class_training(self):
        bad = standard_rows()
        bad[0]["features"][0] = math.inf
        with self.assertRaisesRegex(ValidationError, "nonfinite"):
            walk_forward(bad, [standard_fold()], BASE + timedelta(hours=40), min_samples=2)
        censored = standard_rows()
        censored[0]["status"] = "censored"
        censored_result = walk_forward(
            censored, [standard_fold()], BASE + timedelta(hours=40), min_samples=2
        )
        self.assertEqual(censored_result["excluded_outcomes"]["censored"], 1)
        incomplete = standard_rows()
        incomplete[0]["status"] = "open"
        with self.assertRaisesRegex(ValidationError, "unknown or incomplete"):
            walk_forward(incomplete, [standard_fold()], BASE + timedelta(hours=40), min_samples=2)
        one_class = standard_rows()
        for value in one_class[:6]:
            value["net"] = 1.0
        with self.assertRaisesRegex(ValidationError, "both classes"):
            walk_forward(one_class, [standard_fold()], BASE + timedelta(hours=40), min_samples=2)


class HoldoutAndShadowTests(unittest.TestCase):
    def evidence_path(self):
        handle = tempfile.NamedTemporaryFile(
            dir=Path(__file__).parent, suffix=".sqlite3", delete=False
        )
        handle.close()
        path = Path(handle.name)
        path.unlink()
        self.addCleanup(lambda: path.exists() and path.unlink())
        return path

    def test_final_holdout_is_consumed_once_after_model_is_frozen(self):
        training = standard_rows()[:6]
        model = research.fit(training)
        holdout_rows = [row(f"holdout-{index}", 41 + index * 0.4, index % 2 == 0) for index in range(6)]
        with EvidenceStore(self.evidence_path()) as store:
            experiment = store.register_experiment({"name": "final"})
            store.freeze_holdout(
                "q1",
                {
                    "dataset_sha256": "a" * 64,
                    "start": (BASE + timedelta(hours=40)).isoformat(),
                    "end": (BASE + timedelta(hours=50)).isoformat(),
                    "model": model,
                    "threshold": 0.5,
                },
            )
            result = evaluate_final_holdout(
                store,
                "q1",
                experiment,
                model,
                0.5,
                lambda definition: holdout_rows,
                min_samples=2,
            )
            self.assertEqual(result["status"], "consumed_final_holdout_research_only_no_promotion")
            run = store.read_run(result["run_id"])
            self.assertEqual(run["status"], "success")
            self.assertEqual(run["events"][-1]["kind"], "run_succeeded")
            with self.assertRaises(EvidenceError):
                evaluate_final_holdout(
                    store,
                    "q1",
                    experiment,
                    model,
                    0.5,
                    lambda definition: holdout_rows,
                    min_samples=2,
                )

    def test_invalid_model_fails_before_holdout_is_consumed(self):
        model = research.fit(standard_rows()[:6])
        with EvidenceStore(self.evidence_path()) as store:
            experiment = store.register_experiment({"name": "invalid-model"})
            definition = {
                "dataset_sha256": "b" * 64,
                "start": (BASE + timedelta(hours=40)).isoformat(),
                "end": (BASE + timedelta(hours=50)).isoformat(),
                "model": model,
                "threshold": 0.5,
            }
            store.freeze_holdout("q1", definition)
            with self.assertRaises(ValidationError):
                evaluate_final_holdout(
                    store, "q1", experiment, {}, 0.5, lambda _: [], min_samples=2
                )
            self.assertEqual(store.consume_holdout("q1", experiment), definition)

    def test_failed_holdout_evaluation_is_retained(self):
        model = research.fit(standard_rows()[:6])
        with EvidenceStore(self.evidence_path()) as store:
            experiment = store.register_experiment({"name": "failed-holdout"})
            store.freeze_holdout(
                "q2",
                {
                    "dataset_sha256": "c" * 64,
                    "start": (BASE + timedelta(hours=40)).isoformat(),
                    "end": (BASE + timedelta(hours=50)).isoformat(),
                    "model": model,
                    "threshold": 0.5,
                },
            )
            with self.assertRaises(ValidationError) as caught:
                evaluate_final_holdout(
                    store,
                    "q2",
                    experiment,
                    model,
                    0.5,
                    lambda _: [row("outside", 51, True)],
                    min_samples=2,
                )
            run = store.read_run(caught.exception.run_id)
            self.assertEqual(run["status"], "failure")
            self.assertEqual(run["events"][-1]["kind"], "run_failed")

    def test_shadow_comparison_is_strictly_paired_and_never_promotes(self):
        incumbent = [row("a", 1, False), row("b", 2, True)]
        challenger = [dict(incumbent[0]), dict(incumbent[1])]
        challenger[0]["net"] = 2.0
        challenger[0]["r_multiple"] = 1.0
        report = compare_shadow(incumbent, challenger)
        self.assertTrue(report["dependent_samples"])
        self.assertEqual(report["evaluation_unit"], "paired_dependent_candidate_outcomes")
        self.assertIsNone(report["promotion"])
        with self.assertRaisesRegex(ValidationError, "identical nonempty"):
            compare_shadow(incumbent, challenger[:1])
        changed_identity = [dict(challenger[0]), dict(challenger[1])]
        changed_identity[0]["features"] = [9.0] * len(research.FEATURES)
        with self.assertRaisesRegex(ValidationError, "same observation time and features"):
            compare_shadow(incumbent, changed_identity)


if __name__ == "__main__":
    unittest.main()

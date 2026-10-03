from datetime import datetime, timedelta, timezone
import json
import math
import sqlite3
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from pilot.news_context import FeedSource
from pilot.research_evidence import EvidenceStore
from pilot.research_platform import digest
from pilot.research_supervisor import (ModelUncertainError, ResearchSupervisor,
                                       SupervisorConfig, SupervisorError,
                                       SupervisorStore, register_proposal_with_m6,
                                       serve_supervisor, supervision_document,
                                       validate_local_model)


UTC = timezone.utc


class FakeAdapter:
    identity = {"adapter": "fake_test_only", "model": "fixture"}

    def __init__(self, output=None, error=None):
        self.output = output
        self.error = error
        self.calls = 0

    def generate(self, *args, **kwargs):
        self.calls += 1
        if self.error:
            raise self.error
        return self.output


class ContextAdapter(FakeAdapter):
    def generate(self, prompt, **kwargs):
        self.calls += 1
        frozen = json.loads(prompt)["frozen_input"]
        evidence_id = frozen["documents"][0]["evidence_id"]
        return {"direction": "neutral", "horizon": "days", "uncertainty": "medium",
                "relevance": "Qualitative MNQ context; no guaranteed price response",
                "entities": [], "sectors": [],
                "claims": [{"kind": "fact", "text": "Publisher reported an update",
                            "evidence_ids": [evidence_id]}],
                "evidence_ids": [evidence_id], "contradictory_evidence_ids": [],
                "stale": False}


def enabled(**changes):
    values = {"enabled": True, "model_enabled": True, "model_name": "gpt-oss:20b",
              "local_offline_confirmed": True, "max_job_seconds": 60,
              "stale_after_seconds": 120}
    values.update(changes)
    return SupervisorConfig(**values)


def import_fixture(store, cutoff):
    report = {"dataset_sha256": "b"*64, "identity": ["fixture", "MNQ", 1],
              "policy": {}, "candidates": [{"available_at": cutoff.isoformat()}],
              "outcomes": [{"outcome_available_at": cutoff.isoformat()}],
              "metrics": {"research_independent": {"closed_samples": 1},
                          "account_simulation": {"valid": True}}, "limitations": []}
    report["report_sha256"] = digest(report)
    return store.import_m6_report(report, cutoff=cutoff, imported_at=cutoff)


def empty_news_input(now):
    return {"as_of": now.isoformat(), "evidence_ids": []}


class SupervisorTests(unittest.TestCase):
    def test_reading_missing_store_does_not_create_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            document = supervision_document(root)
            self.assertEqual(document["status"], "disabled")
            self.assertFalse((root / "data" / "m7-supervisor.sqlite").exists())

    def test_readonly_store_uri_supports_spaces_and_hash_characters(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "space # path" / "m7.sqlite"
            with SupervisorStore(path):
                pass
            self.assertEqual(supervision_document(path)["schema_version"], 1)

    def test_foreign_database_is_not_modified(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "foreign.sqlite"
            db = sqlite3.connect(path)
            db.execute("CREATE TABLE runtime(value TEXT)")
            db.commit()
            db.close()
            with self.assertRaisesRegex(SupervisorError, "not owned"):
                SupervisorStore(path)
            db = sqlite3.connect(path)
            self.assertEqual([row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")],
                             ["runtime"])
            db.close()

    def test_strict_configuration_and_local_model_policy(self):
        self.assertEqual(validate_local_model("gpt-oss:20b", True), "gpt-oss:20b")
        with self.assertRaises(SupervisorError):
            validate_local_model("qwen3:cloud", True)
        with self.assertRaises(SupervisorError):
            validate_local_model("qwen3", False)
        with self.assertRaises(SupervisorError):
            SupervisorConfig(max_jobs_per_day=True)

    def test_configure_preserves_uncertain_lock_until_explicit_reset(self):
        with tempfile.TemporaryDirectory() as directory:
            with SupervisorStore(Path(directory) / "m7.sqlite") as store:
                store.configure(enabled())
                store.set_model_lock(True, reason="uncertain fixture")
                store.configure(enabled(max_jobs_per_day=20))
                self.assertTrue(store.config().model_locked)
                store.set_model_lock(False)
                self.assertFalse(store.config().model_locked)

    def test_daily_budget_persists_and_input_is_immutable(self):
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            with SupervisorStore(path) as store:
                store.configure(enabled(max_jobs_per_day=1))
                job = store.enqueue("news_assessment", empty_news_input(now), now=now)
                with self.assertRaisesRegex(SupervisorError, "budget"):
                    store.enqueue("news_assessment", empty_news_input(now), now=now)
            with SupervisorStore(path) as store:
                self.assertEqual(store.enqueue("news_assessment", empty_news_input(now),
                                               now=now, job_id=job), job)
                with self.assertRaisesRegex(SupervisorError, "different immutable"):
                    store.enqueue("news_assessment", {"as_of": now.isoformat(), "evidence_ids": [],
                                                      "freshness_seconds": 900},
                                  now=now, job_id=job)

    def test_single_worker_claim_under_concurrency(self):
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            with SupervisorStore(path) as store:
                store.configure(enabled())
                store.enqueue("news_assessment", empty_news_input(now), now=now)
            barrier = threading.Barrier(2)
            claims = []

            def claim():
                with SupervisorStore(path) as client:
                    barrier.wait()
                    claims.append(client.claim_next(now=now))

            threads = [threading.Thread(target=claim) for _ in range(2)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(5)
            self.assertEqual(sum(item is not None for item in claims), 1)

    def test_interrupted_poll_reservation_preserves_minimum_interval(self):
        now = datetime.now(UTC)
        source = FeedSource(source_id="wire", publisher="Wire",
                            url="https://news.example.test/feed",
                            allowed_hosts=("news.example.test",), min_poll_seconds=900,
                            timeout_seconds=1)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            with SupervisorStore(path) as store:
                store.reserve_news_call(source, now=now)
            with SupervisorStore(path) as store:
                with self.assertRaisesRegex(SupervisorError, "interval"):
                    store.reserve_news_call(source, now=now+timedelta(seconds=10))

    def test_configured_utc_schedule_is_idempotent_across_restart(self):
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        schedule = {"name": "daily-context", "kind": "news_assessment",
                    "hour_utc": now.hour, "minute_utc": now.minute,
                    "input": empty_news_input(now)}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            with SupervisorStore(path) as store:
                store.configure(enabled(schedules=(schedule,)))
                first = ResearchSupervisor(store).schedule_due(now=now)
            with SupervisorStore(path) as store:
                second = ResearchSupervisor(store).schedule_due(now=now)
            self.assertEqual(first, second)
            self.assertEqual(supervision_document(path, now)["budgets"]["jobs_used"], 1)

    def test_stale_recovery_retains_failure_and_locks_model(self):
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            with SupervisorStore(path) as store:
                store.configure(enabled(max_job_seconds=10, stale_after_seconds=10))
                store.enqueue("news_assessment", empty_news_input(now), now=now,
                              deadline_seconds=10)
                self.assertIsNotNone(store.claim_next(now=now))
                self.assertEqual(store.recover_stale(now=now+timedelta(seconds=11)), 1)
                self.assertTrue(store.config().model_locked)
            self.assertEqual(supervision_document(path, now + timedelta(seconds=12))["jobs"][0]["status"], "stale")

    def test_uncertain_dispatch_locks_without_retry_and_reserves_budget(self):
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            adapter = FakeAdapter(error=ModelUncertainError("fixture uncertainty"))
            with SupervisorStore(path) as store:
                store.configure(enabled())
                store.enqueue("news_assessment", empty_news_input(now), now=now)
                ResearchSupervisor(store, adapter).run_once(now=now)
                self.assertTrue(store.config().model_locked)
                store.enqueue("news_assessment", empty_news_input(now), now=now)
                ResearchSupervisor(store, adapter).run_once(now=now)
                self.assertEqual(adapter.calls, 1)
            document = supervision_document(path)
            self.assertEqual(document["configuration"]["model_status"], "locked")
            self.assertEqual(document["budgets"]["model_calls_used"], 1)

    def test_invalid_output_fields_and_nonfinite_values_are_retained_as_failures(self):
        now = datetime.now(UTC)
        output = {"summary": "review", "evidence_ids": [], "observations": [],
                  "limitations": [], "tool": "place_order", "score": math.nan}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            with SupervisorStore(path) as store:
                store.configure(enabled())
                store.enqueue("news_assessment", empty_news_input(now), now=now)
                ResearchSupervisor(store, FakeAdapter(output)).run_once(now=now)
            self.assertEqual(supervision_document(path)["jobs"][0]["status"], "failed")

    def test_valid_proposal_is_pending_and_registration_cannot_promote_or_consume_holdout(self):
        now = datetime.now(UTC)
        proposal = {"hypothesis": "Feature may improve descriptive separation",
                    "rationale": "Observed bounded evidence", "falsification": "No OOS difference",
                    "evidence_ids": ["m6-report"], "evaluation_plan": "Chronological walk-forward",
                    "required_data": "Identified trade prints", "feature_availability": "signal time",
                    "intended_comparison": "baseline vs candidate", "cost_model": "existing M6 costs",
                    "acceptance_criteria": "predeclared descriptive thresholds"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            m6 = Path(directory) / "m7" / "m6.sqlite"
            with SupervisorStore(path) as store:
                store.configure(enabled())
                evidence_id = import_fixture(store, now)
                proposal["evidence_ids"] = [evidence_id]
                store.enqueue("experiment_proposal", {"evidence_ids": [evidence_id]}, now=now)
                ResearchSupervisor(store, FakeAdapter(proposal)).run_once(now=now)
                proposal_id = supervision_document(path)["proposals"][0]["proposal_id"]
                experiment_id, run_id = register_proposal_with_m6(store, proposal_id, m6)
            with EvidenceStore(m6) as evidence:
                record = evidence.read_run(run_id)
            self.assertEqual(record["experiment_id"], experiment_id)
            self.assertEqual(record["definition"]["status"], "pending_human_review")
            self.assertFalse(record["events"][-1]["payload"]["promotion"])
            self.assertFalse(record["events"][-1]["payload"]["holdout_consumed"])

    def test_m6_import_rejects_tampering_and_future_outcomes_as_a_whole(self):
        cutoff = datetime(2026, 10, 2, 12, tzinfo=UTC)
        report = {"dataset_sha256": "a"*64, "identity": ["p", "MNQ", 1],
                  "policy": {}, "candidates": [{"available_at": cutoff.isoformat()}],
                  "outcomes": [{"outcome_available_at": cutoff.isoformat()}],
                  "metrics": {"research_independent": {"closed_samples": 1},
                              "account_simulation": {"valid": True}}, "limitations": []}
        report["report_sha256"] = digest(report)
        with tempfile.TemporaryDirectory() as directory:
            with SupervisorStore(Path(directory) / "m7.sqlite") as store:
                self.assertTrue(store.import_m6_report(report, cutoff=cutoff))
            future = {**report, "outcomes": [{"outcome_available_at": (cutoff+timedelta(seconds=1)).isoformat()}]}
            future["report_sha256"] = digest({key: value for key, value in future.items()
                                               if key != "report_sha256"})
            with SupervisorStore(Path(directory) / "other.sqlite") as store:
                with self.assertRaisesRegex(SupervisorError, "unavailable"):
                    store.import_m6_report(future, cutoff=cutoff)
            tampered = {**report, "policy": {"changed": True}}
            with SupervisorStore(Path(directory) / "third.sqlite") as store:
                with self.assertRaisesRegex(SupervisorError, "hash mismatch"):
                    store.import_m6_report(tampered, cutoff=cutoff)

    def test_opt_in_serve_poll_to_assessment_snapshot_with_fake_transport(self):
        feed = b"<rss><channel><item><guid>n1</guid><title>Policy update</title>" \
               b"<description>Short publisher summary</description></item></channel></rss>"
        source_config = {"source_id": "wire", "publisher": "Wire",
                         "url": "https://news.example.test/feed",
                         "allowed_hosts": ["news.example.test"], "min_poll_seconds": 900,
                         "max_calls_per_day": 48, "max_bytes": 10000, "max_items": 10,
                         "timeout_seconds": 2.0}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "m7.sqlite"
            adapter = ContextAdapter()
            with SupervisorStore(path) as store:
                store.configure(enabled(news_sources=(source_config,)))
                with patch("pilot.research_supervisor.fetch_feed",
                           side_effect=lambda _: (feed, datetime.now(UTC))):
                    self.assertEqual(serve_supervisor(store, max_iterations=1, adapter=adapter), 1)
            document = supervision_document(path)
            self.assertEqual(adapter.calls, 1)
            self.assertEqual(document["news"]["status"], "available")
            self.assertEqual(len(document["news"]["documents"]), 1)
            self.assertEqual(len(document["news"]["assessments"]), 1)
            self.assertFalse(document["controls_trading"])
            original = document["news"]["documents"][0]
            with SupervisorStore(path) as store:
                changed = {key: value for key, value in original.items()
                           if key not in {"evidence_id", "version", "supersedes"}}
                changed.update(title="Corrected policy update", content_sha256="c"*64,
                               first_received_at=datetime.now(UTC).isoformat(),
                               available_at=datetime.now(UTC).isoformat())
                store.ingest_documents([changed])
            revised = supervision_document(path)
            self.assertTrue(revised["news"]["assessments"][0]["stale"])


if __name__ == "__main__":
    unittest.main()

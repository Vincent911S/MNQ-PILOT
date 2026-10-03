"""Acceptance regressions for clock changes and evidence isolation."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from pilot.news_context import FeedSource, parse_feed
from pilot.research_supervisor import ResearchSupervisor, SupervisorStore, SupervisorError, supervision_document, serve_supervisor
from test_research_supervisor import enabled, FakeAdapter, ContextAdapter, import_fixture

UTC = timezone.utc


def review(evidence_id):
    return {'summary': 'Fixture review', 'evidence_ids': [evidence_id],
            'observations': ['Synthetic observation'], 'limitations': ['No performance claim']}


class SupervisorAcceptanceTests(unittest.TestCase):
    def test_scheduled_review_preserves_original_input_across_later_ticks_and_restart(self):
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'm7.sqlite'
            with SupervisorStore(path) as store:
                evidence_id = import_fixture(store, now - timedelta(seconds=1))
                schedule = {'name': 'daily-review', 'kind': 'post_session_review',
                            'hour_utc': now.hour, 'minute_utc': now.minute,
                            'input': {'evidence_ids': [evidence_id]}}
                store.configure(enabled(schedules=(schedule,)))
                first = ResearchSupervisor(store).schedule_due(now=now)
            with SupervisorStore(path) as store:
                second = ResearchSupervisor(store).schedule_due(now=now + timedelta(seconds=7))
                third = ResearchSupervisor(store).schedule_due(now=now + timedelta(seconds=20))
            document = supervision_document(path, now + timedelta(seconds=21))
            self.assertEqual(first, second)
            self.assertEqual(first, third)
            self.assertEqual(document['budgets']['jobs_used'], 1)
            self.assertEqual(len(document['jobs']), 1)

    def test_historical_status_hides_later_completion_and_output(self):
        now = datetime.now(UTC) - timedelta(seconds=10)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'm7.sqlite'
            with SupervisorStore(path) as store:
                store.configure(enabled())
                evidence_id = import_fixture(store, now)
                store.enqueue('post_session_review', {'evidence_ids': [evidence_id]}, now=now)
                ResearchSupervisor(store, FakeAdapter(review(evidence_id))).run_once(now=now)
            historical = supervision_document(path, now + timedelta(seconds=1))
            current = supervision_document(path)
            self.assertEqual(historical['reviews'], [])
            self.assertEqual(historical['jobs'][0]['status'], 'running')
            self.assertIsNone(historical['jobs'][0]['completed_at'])
            self.assertIsNone(historical['jobs'][0]['output_sha256'])
            self.assertEqual(len(current['reviews']), 1)
            self.assertEqual(current['jobs'][0]['status'], 'succeeded')

    def test_model_receives_registry_evidence_and_configured_entity_vocabulary(self):
        now = datetime.now(UTC)
        prompts = []
        class InspectAdapter(FakeAdapter):
            def generate(self, prompt, **kwargs):
                prompts.append(json.loads(prompt))
                return super().generate(prompt, **kwargs)
        with tempfile.TemporaryDirectory() as directory:
            with SupervisorStore(Path(directory) / 'm7.sqlite') as store:
                store.configure(enabled(entity_map={'Nasdaq': {'sectors': ['technology']}}))
                evidence_id = import_fixture(store, now)
                with self.assertRaises(SupervisorError):
                    store.enqueue('post_session_review', {'evidence_ids': [evidence_id],
                                                          'metrics': {'fabricated_profit': 1}})
                store.enqueue('post_session_review', {'evidence_ids': [evidence_id]})
                ResearchSupervisor(store, InspectAdapter(review(evidence_id))).run_once()
        self.assertEqual(prompts[0]['allowed_entities'], ['Nasdaq'])
        self.assertEqual(prompts[0]['allowed_sectors'], ['technology'])
        evidence = prompts[0]['frozen_input']['evidence'][0]
        self.assertEqual(evidence['kind'], 'm6_report_summary')
        self.assertIn('research_independent', evidence['payload']['metrics'])
        self.assertIn('account_simulation', evidence['payload']['metrics'])

    def test_late_result_is_retained_as_failure_without_publishing_review(self):
        now = datetime.now(UTC)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'm7.sqlite'
            with SupervisorStore(path) as store:
                store.configure(enabled())
                evidence_id = import_fixture(store, now)
                store.enqueue('post_session_review', {'evidence_ids': [evidence_id]}, now=now)
                with patch('pilot.research_supervisor.utc_now', side_effect=[now, now + timedelta(seconds=61)]):
                    ResearchSupervisor(store, FakeAdapter(review(evidence_id))).run_once(now=now)
            document = supervision_document(path, now + timedelta(seconds=62))
            self.assertEqual(document['reviews'], [])
            self.assertEqual(document['jobs'][0]['status'], 'failed')
            self.assertIsNotNone(document['jobs'][0]['output_sha256'])

    def test_same_headline_different_claims_survive_news_window_deduplication(self):
        feed = b'<rss><channel><item><guid>a</guid><title>Policy outlook</title><description>Publisher expects easing.</description></item><item><guid>b</guid><title>Policy outlook</title><description>Publisher expects tightening.</description></item></channel></rss>'
        prompts = []
        class CaptureContext(ContextAdapter):
            def generate(self, prompt, **kwargs):
                prompts.append(json.loads(prompt))
                return super().generate(prompt, **kwargs)
        source = {'source_id': 'fixture', 'publisher': 'Fixture',
                  'url': 'https://example.test/feed', 'allowed_hosts': ['example.test']}
        with tempfile.TemporaryDirectory() as directory:
            with SupervisorStore(Path(directory) / 'm7.sqlite') as store:
                store.configure(enabled(news_sources=(source,)))
                with patch('pilot.research_supervisor.fetch_feed', side_effect=lambda _: (feed, datetime.now(UTC))):
                    serve_supervisor(store, max_iterations=1, adapter=CaptureContext())
        documents = prompts[0]['frozen_input']['documents']
        self.assertEqual(len(documents), 2)
        self.assertEqual(documents[0]['story_group'], documents[1]['story_group'])
        self.assertNotEqual(documents[0]['summary'], documents[1]['summary'])

    def test_valid_citation_outside_display_cap_is_not_falsely_stale(self):
        now = datetime.now(UTC) - timedelta(seconds=10)
        source = FeedSource('fixture', 'Fixture', 'https://example.test/feed', ('example.test',))
        def feed(index):
            return ('<rss><channel><item><guid>' + str(index) + '</guid><title>Fixture ' + str(index) + '</title></item></channel></rss>').encode()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'm7.sqlite'
            with SupervisorStore(path) as store:
                store.configure(enabled())
                first = store.ingest_documents(parse_feed(feed(0), source, now))[0]
                store.source_event('fixture', 'available', at=now, next_poll_at=now+timedelta(seconds=900))
                store.enqueue('news_assessment', {'as_of': now.isoformat(),
                                                  'evidence_ids': [first['evidence_id']]}, now=now)
                ResearchSupervisor(store, ContextAdapter()).run_once(now=now)
                for index in range(1, 22):
                    store.ingest_documents(parse_feed(feed(index), source, now+timedelta(seconds=1)))
            document = supervision_document(path)
            self.assertEqual(len(document['news']['documents']), 20)
            self.assertNotIn(first['evidence_id'], [item['evidence_id'] for item in document['news']['documents']])
            self.assertFalse(document['news']['assessments'][0]['stale'])
            stale = supervision_document(path, now+timedelta(seconds=901))
            self.assertEqual(stale['news']['status'], 'stale')
            self.assertTrue(stale['news']['assessments'][0]['stale'])


if __name__ == '__main__': unittest.main()

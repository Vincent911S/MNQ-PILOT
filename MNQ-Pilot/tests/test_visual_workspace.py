"""Phase-2 visual workspace evidence tests; synthetic and broker-free."""
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen
import json
import shutil
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from pilot.agent_contracts import EvaluationContext, FrozenMap
from pilot.agent_interfaces import capture_market_frame
from pilot.domain import Config
from pilot.market import Bar, Market
from pilot.market_data import TradeEvent
from pilot.server import App, ROOT, handler
from pilot.visual_runtime import (
    ActivityJournal, ActivityRecord, VisualAgentRuntime, evaluate_market_frame,
    visual_code_digest,
)
from pilot.visual_workspace import (
    VisualWorkspaceError, _cache, _cache_lock, visual_workspace_document,
)


NOW = datetime(2026, 10, 2, 18, tzinfo=timezone.utc)


def frame_for(sequence=10):
    market = Market(Config())
    start = NOW - timedelta(minutes=10)
    for index in range(9):
        market.bars.append(Bar(
            (start + timedelta(minutes=index)).isoformat(),
            100, 101, 99, 100, 100, 0, 100))
    final = Bar((start + timedelta(minutes=9)).isoformat(),
                100, 102, 99, 101.5, 100, 30, 100)
    market.bars.append(final)
    market.vwaps.extend((99.0, 100.0, 101.0))
    market.pv = 100
    market.volume = 1
    market.anchor = NOW.replace(hour=13, minute=30)
    event = TradeEvent('MNQ-SYNTHETIC', 'visual-workspace-test', sequence,
                       NOW, NOW, final.close, 1, 1, provider='synthetic')
    market.last = event.to_print()
    context = EvaluationContext.for_event(
        event, market.cfg, epoch_id='visual-workspace-test', evaluated_at=NOW,
        expires_at=NOW + timedelta(seconds=market.cfg.stale_seconds),
        input_basis='synthetic_trade_replay', config_version='test-config-v1',
        code_version=visual_code_digest())
    return capture_market_frame(market, event, context)


def wait_for(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(.01)
    raise AssertionError('timed out waiting for visual runtime')


def add_test_sentiment(frames, **_):
    for frame in frames:
        frame['sentiment'] = {'status': 'historical' if frame['historical'] else 'current'}


class VisualWorkspaceTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        with _cache_lock:
            _cache.clear()

    def runtime_sample(self):
        runtime = VisualAgentRuntime(self.folder)
        self.addCleanup(lambda: runtime.close() if not runtime.journal or
                        not runtime.journal.closed else None)
        self.assertTrue(runtime.submit(frame_for()))
        wait_for(lambda: runtime.snapshot(as_of=NOW)['completed'] == 1)
        return runtime

    @patch('pilot.visual_workspace._add_sentiment', side_effect=add_test_sentiment)
    def test_live_runtime_journal_exposes_complete_chart_linked_evidence(self, _sentiment):
        runtime = self.runtime_sample()
        state = runtime.snapshot(as_of=NOW)
        run = state['journal']['run_file']
        document = visual_workspace_document(
            self.folder, active_run=run, runtime=state, now=NOW)
        self.assertEqual((document['schema_version'], document['mode']), (2, 'live'))
        self.assertEqual(document['integrity'], 'verified')
        self.assertEqual([record['kind'] for record in document['records']],
                         ['task', 'outcome', 'decision'])
        self.assertEqual(len(document['frames']), 1)
        frame = document['frames'][0]
        self.assertTrue(frame['current'])
        self.assertFalse(frame['historical'])
        self.assertEqual(len(frame['bars']), 10)
        self.assertEqual(frame['price'], 101.5)
        self.assertEqual(frame['chart_basis'], 'synthetic_trade_replay')
        self.assertEqual(frame['strategy']['__type__'],
                         'pilot.agent_contracts.StrategyEvaluation')
        self.assertEqual(frame['decision']['decision_id'], frame['decision_id'])
        self.assertEqual(frame['sentiment']['status'], 'current')

    def test_latest_live_expired_frame_uses_wall_time_and_reports_stale(self):
        runtime = self.runtime_sample()
        expiry = frame_for().context.expires_at
        state = runtime.snapshot(as_of=expiry)
        document = visual_workspace_document(
            self.folder, active_run=state['journal']['run_file'],
            runtime=state, now=expiry)
        frame = document['frames'][0]
        self.assertFalse(frame['current'])
        self.assertTrue(frame['historical'])
        self.assertEqual(frame['sentiment']['status'], 'stale')
        self.assertEqual(frame['sentiment']['reasons'], ['FRAME_EXPIRED'])

    def test_invalidated_latest_generation_cannot_revive_as_historical_ready(self):
        runtime = self.runtime_sample()
        runtime.invalidate('TEST_GENERATION_RESET')
        state = runtime.snapshot(as_of=NOW)
        document = visual_workspace_document(
            self.folder, active_run=state['journal']['run_file'],
            runtime=state, now=NOW)
        frame = document['frames'][0]
        self.assertFalse(frame['current'])
        self.assertTrue(frame['historical'])
        self.assertEqual(frame['recorded_status'], 'current')
        self.assertEqual(frame['sentiment']['status'], 'invalid')
        self.assertEqual(frame['sentiment']['reasons'], ['INVALIDATED_FRAME'])

    def legacy_journal(self):
        frame = frame_for()
        bundle = evaluate_market_frame(frame, evaluated_at=NOW)
        journal = ActivityJournal(self.folder / 'data' / 'visual-desk')
        task_id = 'visual-task:legacy'
        journal.append(ActivityRecord.for_frame(
            'task', NOW, 0, 'submitted', frame, task_id=task_id,
            payload=FrozenMap(())))
        journal.append(ActivityRecord.for_frame(
            'outcome', NOW, 0, 'completed', frame, task_id=task_id,
            payload=FrozenMap((
                ('technical', bundle.technical), ('regime', bundle.regime),
                ('strategy', bundle.strategy), ('order_flow', bundle.order_flow),
            ))))
        journal.append(ActivityRecord.for_frame(
            'decision', NOW, 0, 'current', frame, task_id=task_id,
            decision_id=bundle.decision.decision_id,
            payload=FrozenMap((('decision', bundle.decision),))))
        journal.close()
        return journal.path

    @patch('pilot.visual_workspace._add_sentiment', side_effect=add_test_sentiment)
    def test_phase1_journal_has_explicit_missing_chart_basis_and_is_historical(self, _):
        path = self.legacy_journal()
        document = visual_workspace_document(self.folder, requested_run=path.name)
        frame = document['frames'][0]
        self.assertEqual(document['mode'], 'archive')
        self.assertEqual(frame['bars'], [])
        self.assertIsNone(frame['price'])
        self.assertEqual(frame['chart_basis'], 'missing_chart_context_phase1')
        self.assertFalse(frame['current'])
        self.assertTrue(frame['historical'])
        self.assertEqual(frame['sentiment']['status'], 'historical')

    @patch('pilot.visual_workspace._add_sentiment', side_effect=add_test_sentiment)
    def test_active_partial_tail_uses_verified_prefix_but_archive_reports_error(self, _):
        path = self.legacy_journal()
        original = path.read_bytes()
        path.write_bytes(original + b'{"sequence":4')
        active = visual_workspace_document(
            self.folder, active_run=path.name,
            runtime={'generation': 0, 'status': 'running', 'latest': None})
        self.assertEqual(active['integrity'], 'verified_complete_prefix')
        self.assertTrue(active['truncated'])
        self.assertEqual(len(active['frames']), 1)

        archived = visual_workspace_document(self.folder, requested_run=path.name)
        self.assertEqual(archived['integrity'], 'failed')
        self.assertEqual(archived['error'], 'truncated_final_record')
        self.assertEqual(archived['records'], [])

        path.write_bytes(original)
        recovered = visual_workspace_document(self.folder, requested_run=path.name)
        self.assertEqual(recovered['integrity'], 'verified')
        self.assertEqual(len(recovered['frames']), 1)

    @patch('pilot.visual_workspace._add_sentiment', side_effect=add_test_sentiment)
    def test_complete_outcome_is_not_a_frame_until_its_decision_is_published(self, _):
        path = self.legacy_journal()
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(b''.join(lines[:2]))
        runtime = {'generation': 0, 'status': 'running', 'latest': None}
        incomplete = visual_workspace_document(
            self.folder, active_run=path.name, runtime=runtime)
        self.assertEqual([record['kind'] for record in incomplete['records']],
                         ['task', 'outcome'])
        self.assertEqual(incomplete['frames'], [])

        path.write_bytes(b''.join(lines))
        complete = visual_workspace_document(
            self.folder, active_run=path.name, runtime=runtime)
        self.assertEqual(len(complete['frames']), 1)

    def test_active_reader_never_hides_interior_corruption(self):
        path = self.legacy_journal()
        lines = path.read_bytes().splitlines(keepends=True)
        envelope = json.loads(lines[1])
        envelope['record']['status'] = 'tampered'
        lines[1] = (json.dumps(envelope, sort_keys=True, separators=(',', ':')) + '\n').encode()
        path.write_bytes(b''.join(lines))
        document = visual_workspace_document(
            self.folder, active_run=path.name,
            runtime={'generation': 0, 'status': 'running', 'latest': None})
        self.assertEqual(document['integrity'], 'failed')
        self.assertEqual(document['error'], 'journal_chain_mismatch')
        self.assertEqual(document['frames'], [])

    def test_run_selection_rejects_traversal_and_symlinks(self):
        with self.assertRaisesRegex(VisualWorkspaceError, 'invalid_run'):
            visual_workspace_document(self.folder, requested_run='../outside.jsonl')
        path = self.legacy_journal()
        alias = path.with_name('alias.jsonl')
        alias.write_bytes(path.read_bytes())
        with patch('pilot.visual_workspace._is_symlink',
                   side_effect=lambda candidate: candidate == alias):
            with self.assertRaisesRegex(VisualWorkspaceError, 'invalid_run'):
                visual_workspace_document(self.folder, requested_run=alias.name)

    @patch('pilot.visual_workspace._add_sentiment', side_effect=add_test_sentiment)
    def test_cached_results_are_isolated_from_query_mutation_and_cache_is_bounded(self, _):
        paths = [self.legacy_journal()]
        first = visual_workspace_document(self.folder, requested_run=paths[0].name)
        first['frames'][0]['decision']['reasons'].append('QUERY_MUTATION')
        second = visual_workspace_document(self.folder, requested_run=paths[0].name)
        self.assertNotIn('QUERY_MUTATION', second['frames'][0]['decision']['reasons'])

        directory = self.folder / 'data' / 'visual-desk'
        source = paths[0].read_bytes()
        for index in range(5):
            path = directory / f'archive-{index}.jsonl'
            path.write_bytes(source)
            visual_workspace_document(self.folder, requested_run=path.name)
        with _cache_lock:
            self.assertLessEqual(len(_cache), 4)


class VisualWorkspaceApiTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT / 'config.json', self.folder / 'config.json')
        shutil.copytree(ROOT / 'dist', self.folder / 'dist')
        self.app = App(self.folder)
        self.addCleanup(self.app.close)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), handler(self.app))
        self.addCleanup(self.server.server_close)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.url = f'http://127.0.0.1:{self.server.server_port}'

    def test_endpoint_uses_existing_host_validation_and_does_not_choose_an_archive(self):
        archive = self.folder / 'data' / 'visual-desk' / 'archive.jsonl'
        archive.parent.mkdir(parents=True)
        archive.write_bytes(b'')
        with urlopen(self.url + '/api/visual-desk') as response:
            document = json.load(response)
        self.assertEqual(document['mode'], 'live')
        self.assertIsNone(document['run_id'])
        self.assertEqual(document['records'], [])
        self.assertEqual(document['integrity'], 'not_available')
        self.assertEqual(document['runs'][0]['id'], 'archive.jsonl')
        self.assertFalse(document['runs'][0]['active'])

        request = Request(self.url + '/api/visual-desk', headers={'Host': 'example.test'})
        with self.assertRaises(HTTPError) as failure:
            urlopen(request)
        self.assertEqual(failure.exception.code, 403)

    def test_workspace_script_is_served_with_the_existing_local_asset_policy(self):
        with urlopen(self.url + '/desk.js') as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers.get_content_type(),
                             'application/javascript')
            self.assertGreater(len(response.read()), 100)

    def test_versioned_assets_and_research_team_read_only_endpoint(self):
        with urlopen(self.url + '/desk.js?v=research-team-1') as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b'/api/research-team', response.read())
        with urlopen(self.url + '/api/research-team') as response:
            doc = json.load(response)
        self.assertEqual(doc['status'], 'not_started')
        self.assertFalse(doc['controls_trading'])
        self.assertFalse((self.folder/'reports/research-team').exists())
        for request, code in [(Request(self.url+'/api/research-team', headers={'Host':'example.test'}), 403),
                              (Request(self.url+'/api/research-team?run=anything'), 400),
                              (Request(self.url+'/api/research-team', data=b'{}'), 403)]:
            with self.assertRaises(HTTPError) as error: urlopen(request)
            self.assertEqual(error.exception.code, code)

    def test_invalid_run_is_a_sanitized_bad_request(self):
        with self.assertRaises(HTTPError) as failure:
            urlopen(self.url + '/api/visual-desk?run=..%2Fsecret.jsonl')
        self.assertEqual(failure.exception.code, 400)
        self.assertEqual(json.load(failure.exception), {'error': 'invalid_run'})

    def test_research_endpoint_is_read_only_and_uses_the_same_host_guard(self):
        with urlopen(self.url + '/api/desk-research') as response:
            document = json.load(response)
        self.assertEqual(document['schema_version'], 1)
        self.assertEqual(document['status'], 'insufficient_data')
        self.assertFalse(document['controls_trading'])
        request = Request(self.url + '/api/desk-research',
                          headers={'Host': 'example.test'})
        with self.assertRaises(HTTPError) as failure:
            urlopen(request)
        self.assertEqual(failure.exception.code, 403)


if __name__ == '__main__':
    unittest.main()

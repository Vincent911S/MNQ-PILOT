"""Phase-1 visual desk runtime tests; offline, synthetic, and broker-free."""
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import shutil
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import Mock, patch

from pilot.agent_contracts import EvaluationContext, stable_json
from pilot.agent_interfaces import capture_market_frame
from pilot.domain import Config
from pilot.feeds import demo_prints
from pilot.market import Bar, Market
from pilot.market_data import TradeEvent
from pilot.server import App, ROOT, main
from pilot.visual_runtime import (
    ActivityJournal, ActivityJournalError, ActivityRecord, VisualAgentRuntime,
    evaluate_market_frame, verify_activity_journal, visual_code_digest,
)


NOW = datetime(2026, 10, 2, 18, tzinfo=timezone.utc)


def frame_for(side=1, sequence=10):
    market = Market(Config())
    start = NOW - timedelta(minutes=10)
    for index in range(9):
        market.bars.append(Bar(
            (start + timedelta(minutes=index)).isoformat(),
            100, 101, 99, 100, 100, 0, 100))
    if side == 1:
        final = Bar((start + timedelta(minutes=9)).isoformat(),
                    100, 102, 99, 101.5, 100, 30, 100)
        market.vwaps.extend((99.0, 100.0, 101.0))
    else:
        final = Bar((start + timedelta(minutes=9)).isoformat(),
                    100, 101, 99, 100, 100, 0, 100)
        market.vwaps.extend((100.0, 100.0, 100.0))
    market.bars.append(final)
    market.pv=100;market.volume=1;market.anchor=NOW.replace(hour=13,minute=30)
    event = TradeEvent('MNQ-SYNTHETIC', 'synthetic-test', sequence, NOW, NOW,
                       final.close, 1, side if side else 0, provider='synthetic')
    market.last = event.to_print()
    context = EvaluationContext.for_event(
        event, market.cfg, epoch_id='synthetic-test', evaluated_at=NOW,
        expires_at=NOW + timedelta(seconds=market.cfg.stale_seconds),
        input_basis='synthetic_trade_replay', config_version='test-config-v1',
        code_version=visual_code_digest())
    return capture_market_frame(market, event, context)


def wait_for(predicate, timeout=5):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():return
        time.sleep(.01)
    raise AssertionError('timed out waiting for observer state')


class PureEvaluationTests(unittest.TestCase):
    def test_repeated_nonempty_m3_m4_evaluation_is_identical_and_explicit_time_ages(self):
        frame = frame_for(1)
        first = evaluate_market_frame(frame, evaluated_at=NOW)
        second = evaluate_market_frame(frame, evaluated_at=NOW)
        self.assertEqual(stable_json(first), stable_json(second))
        self.assertIsNotNone(first.strategy.candidate)
        self.assertEqual(first.decision.selected_candidate, first.strategy.candidate)
        self.assertEqual(first.decision.selected_candidate.signal.to_dict(),
                         frame.signal.to_dict())

        stale = evaluate_market_frame(
            frame, evaluated_at=frame.context.expires_at + timedelta(microseconds=1))
        self.assertEqual(stale.strategy.status.value, 'stale')
        self.assertIsNone(stale.decision.selected_candidate)
        self.assertIn('INPUT_EXPIRED:continuation-strategy-agent-v1',
                      stale.decision.reasons)

    def test_unpinned_or_mutable_order_flow_is_rejected_before_handoff(self):
        frame = frame_for(0)
        with self.assertRaisesRegex(ValueError, 'explicitly pinned'):
            evaluate_market_frame(frame, evaluated_at=NOW, order_flow=object())

    def test_full_synthetic_demo_retains_nonempty_m3_m4_golden_parity(self):
        market = Market(Config())
        signals = []
        frames = 0
        for sequence, trade in enumerate(demo_prints(), 1):
            if market.update(trade) is None:continue
            event = TradeEvent(
                'MNQ-DEMO','synthetic-golden',sequence,trade.timestamp,trade.timestamp,
                trade.price,trade.volume,trade.side,provider='synthetic')
            context = EvaluationContext.for_event(
                event,market.cfg,epoch_id='synthetic-golden',evaluated_at=trade.timestamp,
                expires_at=trade.timestamp+timedelta(seconds=market.cfg.stale_seconds),
                input_basis='synthetic_trade_replay',config_version='test-config-v1',
                code_version=visual_code_digest())
            frame = capture_market_frame(market,event,context)
            result = evaluate_market_frame(frame,evaluated_at=trade.timestamp)
            frames += 1
            self.assertEqual(result.decision.selected_candidate,result.strategy.candidate)
            if result.decision.selected_candidate:
                signals.append(result.decision.selected_candidate.signal.to_dict())
        digest=hashlib.sha256(json.dumps(
            signals,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
        self.assertEqual((frames,len(signals)),(1347,140))
        self.assertEqual(digest,'028dc43b878d6d949ab27a3b90b7dccf1c301b65991304bbbc37bead8c474f20')


class JournalTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def record(self):
        return ActivityRecord('task', NOW, 0, 'submitted', payload={'test': True})

    def test_exclusive_hash_chain_detects_tamper_and_truncation(self):
        journal = ActivityJournal(self.folder, byte_budget=4096)
        path = journal.path
        journal.append(self.record());journal.close()
        verified = verify_activity_journal(path)
        self.assertEqual(verified['records'], 1)
        original = path.read_bytes()

        document = json.loads(original)
        document['record']['status'] = 'changed'
        path.write_text(json.dumps(document, sort_keys=True, separators=(',', ':'))+'\n')
        with self.assertRaisesRegex(ActivityJournalError, 'chain'):
            verify_activity_journal(path)

        path.write_bytes(original[:-1])
        with self.assertRaisesRegex(ActivityJournalError, 'truncated'):
            verify_activity_journal(path)

    def test_byte_budget_preserves_prior_complete_record(self):
        journal = ActivityJournal(self.folder, byte_budget=1024)
        journal.append(self.record())
        before = journal.path.read_bytes()
        with self.assertRaisesRegex(ActivityJournalError, 'budget'):
            journal.append(ActivityRecord(
                'outcome', NOW, 0, 'completed', payload={'large': 'x' * 2000}))
        self.assertEqual(journal.path.read_bytes(), before)
        journal.close()
        self.assertEqual(verify_activity_journal(journal.path)['records'], 1)


class RuntimeLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.runtimes = []

    def tearDown(self):
        for runtime in self.runtimes:
            if runtime.worker and runtime.worker.is_alive():
                runtime.close()

    def runtime(self, **values):
        result = VisualAgentRuntime(self.folder, **values)
        self.runtimes.append(result)
        return result

    def test_lazy_start_persist_before_publish_and_snapshot_ages_without_new_id(self):
        runtime = self.runtime()
        self.assertIsNone(runtime.worker)
        self.assertIsNone(runtime.snapshot(as_of=NOW)['journal'])
        frame = frame_for(1)
        self.assertTrue(runtime.submit(frame))
        wait_for(lambda: runtime.snapshot(as_of=NOW)['completed'] == 1)
        fresh = runtime.snapshot(as_of=NOW)
        self.assertEqual(fresh['latest']['status'], 'ready')
        self.assertTrue(fresh['latest']['current'])
        self.assertIsNotNone(fresh['latest']['selected_candidate_id'])
        self.assertGreaterEqual(fresh['journal']['records'], 3)
        decision_id = fresh['latest']['decision_id']
        records = fresh['journal']['records']

        early = runtime.snapshot(as_of=NOW-timedelta(microseconds=1))
        self.assertEqual(early['status'], 'not_yet_available')
        self.assertEqual(early['latest']['status'], 'not_yet_available')
        self.assertFalse(early['latest']['current'])
        self.assertIsNone(early['latest']['selected_candidate_id'])
        self.assertEqual(early['latest']['archived_selected_candidate_id'],
                         fresh['latest']['selected_candidate_id'])
        self.assertEqual(early['latest']['decision_id'],decision_id)

        old = runtime.snapshot(as_of=frame.context.expires_at)
        self.assertEqual(old['latest']['status'], 'stale')
        self.assertEqual(old['status'], 'stale')
        self.assertEqual(old['latest']['decision_id'], decision_id)
        self.assertEqual(old['journal']['records'], records)
        self.assertEqual(old['scope'], 'continuation_shadow_only')
        self.assertEqual(old['latest']['order_flow_reason'], 'NO_PINNED_ORDER_FLOW_SOURCE')

    def test_queue_overflow_and_generation_invalidation_are_explicit(self):
        entered, release = threading.Event(), threading.Event()
        def blocked(frame, *, evaluated_at, order_flow=None):
            entered.set()
            if not release.wait(5):raise TimeoutError('test release missing')
            return evaluate_market_frame(frame, evaluated_at=evaluated_at,
                                         order_flow=order_flow)
        runtime = self.runtime(queue_capacity=1, _evaluator_for_test=blocked)
        frame = frame_for(1,10)
        self.assertTrue(runtime.submit(frame))
        self.assertTrue(entered.wait(3))
        self.assertTrue(runtime.submit(frame_for(1,11)))
        self.assertFalse(runtime.submit(frame_for(1,12)))
        runtime.invalidate('TEST_EPOCH_CHANGED')
        release.set()
        wait_for(lambda: runtime.snapshot(as_of=NOW)['completed'] == 2)
        state = runtime.snapshot(as_of=NOW)
        self.assertEqual(state['dropped'], 1)
        self.assertEqual(state['last_gap']['reason'], 'queue_capacity_exceeded')
        self.assertIsNone(state['latest'])
        runtime.close()
        verified = verify_activity_journal(runtime.journal.path)
        self.assertGreaterEqual(verified['records'], 6)

    def test_evaluation_and_storage_failures_are_sanitized_and_halt_only_observer(self):
        def fail(*args, **kwargs):
            raise RuntimeError('secret=must-not-appear')
        runtime = self.runtime(_evaluator_for_test=fail)
        self.assertTrue(runtime.submit(frame_for(0)))
        wait_for(lambda: runtime.snapshot(as_of=NOW)['errors'] == 1)
        state = runtime.snapshot(as_of=NOW)
        self.assertEqual(state['last_error'],
                         {'kind': 'RuntimeError', 'reason': 'evaluation_error'})
        runtime.close()
        self.assertNotIn(b'secret=must-not-appear', runtime.journal.path.read_bytes())

        tiny = self.runtime(journal_byte_budget=1024)
        self.assertTrue(tiny.submit(frame_for(1)))
        wait_for(lambda: tiny.snapshot(as_of=NOW)['status'] == 'failed')
        failed = tiny.snapshot(as_of=NOW)
        self.assertFalse(tiny.submit(frame_for(1)))
        self.assertEqual(failed['diagnostic']['kind'], 'ActivityJournalError')
        self.assertIsNone(failed['latest'])

    def test_close_is_bounded_and_never_closes_storage_while_worker_lives(self):
        entered, release = threading.Event(), threading.Event()
        def blocked(frame, *, evaluated_at, order_flow=None):
            entered.set();release.wait(5)
            return evaluate_market_frame(frame, evaluated_at=evaluated_at)
        runtime = self.runtime(_evaluator_for_test=blocked)
        runtime.submit(frame_for(1));self.assertTrue(entered.wait(3))
        with self.assertRaisesRegex(RuntimeError, 'remains open'):
            runtime.close(timeout=.05)
        self.assertFalse(runtime.journal.closed)
        self.assertFalse(runtime.submit(frame_for(1)))
        release.set();runtime.close(timeout=3)
        self.assertTrue(runtime.journal.closed)


class AppIntegrationTests(unittest.TestCase):
    def make_app(self):
        folder = Path(self.enterContext(tempfile.TemporaryDirectory(dir=ROOT/'data')))
        shutil.copy(ROOT/'config.json', folder/'config.json')
        app = App(folder);app.adaptive_enabled=False
        self.addCleanup(app.close)
        app.change_source('demo')
        return app

    def test_identified_capture_preserves_paper_path_and_plain_history_is_skipped(self):
        observed, control = self.make_app(), self.make_app()
        observed.contract={'id':'MNQ-DEMO','name':'Synthetic MNQ demo'}
        observed.connection_id='synthetic-app-test'
        # A short burst stays below the bounded queue; overflow is exercised
        # separately with a deliberately blocked worker.
        prints = list(demo_prints())[:24]
        completed = 0
        last_completed_sequence = None
        for sequence, trade in enumerate(prints, 1):
            before = observed.engine.market.current.timestamp if observed.engine.market.current else None
            observed.receive_event(TradeEvent(
                'MNQ-DEMO','synthetic-app-test',sequence,trade.timestamp,trade.timestamp,
                trade.price,trade.volume,trade.side,provider='synthetic'))
            control.receive(trade)
            after = observed.engine.market.current.timestamp if observed.engine.market.current else None
            completed += before is not None and before != after
            if before is not None and before != after:last_completed_sequence=sequence
        self.assertGreater(completed, 0)
        self.assertEqual(observed.engine.snapshot(), control.engine.snapshot())
        wait_for(lambda: observed.visual_agents.snapshot(as_of=prints[-1].timestamp)['completed'] == completed)
        wait_for(lambda: control.visual_agents.snapshot(as_of=prints[-1].timestamp)['missing_provenance'] == completed)
        state = observed.visual_agents.snapshot(as_of=prints[-1].timestamp)
        self.assertEqual(state['submitted'], completed)
        self.assertEqual(state['latest']['provider'], 'synthetic')
        self.assertEqual(state['latest']['connection_id'], 'synthetic-app-test')
        self.assertEqual(state['latest']['receipt_watermark'], last_completed_sequence)
        skipped = control.visual_agents.snapshot(as_of=prints[-1].timestamp)
        self.assertEqual(skipped['submitted'], 0)
        self.assertEqual(skipped['last_gap']['reason'], 'missing_trade_event')

        observed.change_source('demo')
        invalidated = observed.visual_agents.snapshot(as_of=prints[-1].timestamp)
        self.assertFalse(invalidated['latest']['current'])
        self.assertEqual(invalidated['latest']['status'], 'invalidated')

    def test_capture_and_telemetry_start_failures_cannot_break_existing_print_path(self):
        app = self.make_app()
        trades = list(demo_prints())[:70]
        app.contract={'id':'MNQ-DEMO','name':'Synthetic MNQ demo'}
        app.connection_id='synthetic-capture-failure'
        with patch('pilot.server.capture_market_frame',side_effect=RuntimeError('private detail')):
            for sequence,trade in enumerate(trades,1):
                app.receive_event(TradeEvent(
                    'MNQ-DEMO','synthetic-capture-failure',sequence,
                    trade.timestamp,trade.timestamp,trade.price,trade.volume,trade.side,
                    provider='synthetic'))
        self.assertIsNotNone(app.engine.market.last)
        wait_for(lambda: app.visual_agents.snapshot(as_of=trades[-1].timestamp)['errors'] > 0)
        self.assertIsNone(app.visual_agents.snapshot(as_of=trades[-1].timestamp)['latest'])

        telemetry = self.make_app()
        with patch.object(telemetry.visual_agents,'_ensure_worker',
                          side_effect=RuntimeError('thread detail')):
            for trade in trades:telemetry.receive(trade)
        self.assertIsNotNone(telemetry.engine.market.last)
        self.assertEqual(telemetry.visual_observer_fallback,
                         {'kind':'RuntimeError','reason':'observer_hook_failed'})

    def test_launcher_interrupt_closes_visual_observer_after_http_server(self):
        app=Mock();http=Mock();http.serve_forever.side_effect=KeyboardInterrupt
        with patch.object(sys,'argv',['mnq-pilot','--no-browser']), \
                patch('pilot.server.App',return_value=app), \
                patch('pilot.server.ThreadingHTTPServer',return_value=http), \
                patch('pilot.server.handler',return_value=object()), \
                patch('pilot.server.threading.Thread') as thread:
            main()
        thread.return_value.start.assert_called_once_with()
        app.stop.assert_called_once_with()
        http.server_close.assert_called_once_with()
        app.visual_agents.close.assert_called_once_with()


if __name__ == '__main__':unittest.main()

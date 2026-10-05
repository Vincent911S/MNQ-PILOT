from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import shutil
import unittest
from unittest.mock import patch

from pilot.backtest import CandleMarket
from pilot.domain import Config, Print, stamp
from pilot.forward_live import MarketOnlyClient
from pilot.forward_live import main as run_forward
from pilot.forward_replay import replay
from pilot.forward_paper import ForwardMarket, ForwardStudy, load_candidates
from pilot.market_data import TradeEvent
from pilot.projectx import ProjectX, ProjectXError
from pilot.research_strategies import Observation, Variant, build_tapes, observe
from pilot.sessions import paper_config

BASE = stamp('2026-10-05T13:30:00Z')
SPEC = Variant('channel_breakout', 5, 0., 1., 2.5, 'both')


def event(i, seconds, price=23000., connection='a', received=None):
    at = BASE + timedelta(seconds=seconds)
    return TradeEvent('CON.F.US.MNQ.Z26', connection, i, received or at, at, price, 1)


class ForwardTests(unittest.TestCase):
    def setUp(self):
        self.cfg = paper_config(Config(), 'ny', 'scalp')

    def study(self):
        study = ForwardStudy(self.cfg, (SPEC,), 'CON.F.US.MNQ.Z26', BASE)
        self.addCleanup(study.close)
        return study

    def test_transport_blocks_every_account_and_mutating_endpoint_even_if_armed(self):
        client = MarketOnlyClient('fake', 'fake')
        client.practice_id = 1
        for path in (ProjectX.READ | ProjectX.WRITE) - {'Contract/available'}:
            for method in (client.call, client._request):
                with self.subTest(path=path, method=method.__name__), self.assertRaises(ProjectXError):
                    method(path, {})
        with patch.object(ProjectX, '_request', return_value={'success': True}) as transport:
            client._request('Contract/available', {})
            transport.assert_called_once()

    def test_checked_in_shortlist_contains_exactly_eighteen_unchanged_identities(self):
        specs, digest = load_candidates(Path(__file__).resolve().parents[1]/'config/forward-shortlist.json')
        self.assertEqual(len(specs), 18)
        self.assertEqual(len(digest), 64)
        self.assertEqual(sum(s.family == 'band_reversion' for s in specs), 3)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory)/'bad.json'
            path.write_text('[]')
            with self.assertRaises(ValueError):
                load_candidates(path)

    def test_no_duplicate_receipt_wrong_contract_or_unknown_provider(self):
        study = self.study()
        e = event(1, 0)
        self.assertTrue(study.accept(e, e.received_at))
        for bad in (e, replace(e, contract_id='other'), replace(e, provider='synthetic')):
            with self.assertRaises(ValueError):
                study.accept(bad, e.received_at)

    def test_stale_future_and_queue_delay_reset_without_fills(self):
        for age, delay in ((11, 0), (-2, 0), (0, 3)):
            study = self.study()
            e = event(1, 0, received=BASE+timedelta(seconds=age))
            self.assertFalse(study.accept(e, e.received_at+timedelta(seconds=delay)))
            self.assertEqual(study.rejected, 1)
            self.assertFalse(study.engines[SPEC.identity].journal.trades())

    def test_partial_join_minute_is_not_feature_warmup(self):
        market = ForwardMarket(self.cfg, SPEC, BASE+timedelta(seconds=15))
        for seconds in (15, 59, 60, 119, 120):
            market.update(Print(BASE+timedelta(seconds=seconds), 23000., 1))
        self.assertEqual(len(market.features.bars), 1)
        self.assertEqual(stamp(market.features.bars[0].timestamp), BASE+timedelta(minutes=1))
        self.assertNotEqual(market.features.vwap_first, self.cfg.vwap_anchor(BASE))

    def test_shared_completed_bar_observations_match_offline_prefixes(self):
        market = ForwardMarket(self.cfg, SPEC, BASE)
        closed_bars = []
        for minute in range(25):
            for second, offset in ((0, 0), (20, 4), (40, -2), (59, 1)):
                closed = market.update(Print(BASE+timedelta(minutes=minute, seconds=second),
                                             23000.+minute+offset, 1))
                if closed:
                    closed_bars.append(closed)
                    tape = build_tapes(closed_bars, self.cfg, [SPEC])[SPEC.entry_key]
                    key = (stamp(closed.timestamp)+timedelta(minutes=1)).isoformat()
                    self.assertEqual(market.observation, tape.get(key))

    def test_signal_cannot_be_eligible_before_triggering_receipt(self):
        market = ForwardMarket(self.cfg, SPEC, BASE)
        market.observation = Observation(BASE.isoformat(), 1, 23000., 5., 22998., 1.)
        market.receipt = BASE+timedelta(seconds=1)
        market.identity = event(1, 0).metadata()
        signal = market.signals(self.cfg)[0]
        self.assertEqual(stamp(signal.timestamp), market.receipt)
        self.assertEqual(signal.setup_context['feature_completed_at'], BASE.isoformat())

    def test_disconnect_censors_open_position_and_never_fabricates_close(self):
        study = self.study()
        engine = study.engines[SPEC.identity]
        engine.position = {'remaining': 1, 'entry': 23000., 'side': 1}
        study.boundary('disconnect', BASE)
        self.assertIn(SPEC.identity, study.censored)
        self.assertFalse(engine.armed)
        self.assertTrue(engine.position)
        e = event(1, 1, price=23500., connection='new')
        study.accept(e, e.received_at)
        self.assertFalse(engine.journal.trades())
        self.assertIsNone(study.report()['candidates'][0]['metrics'])

    def test_flat_reconnect_rewarms_and_retains_account_balance(self):
        study = self.study()
        engine = study.engines[SPEC.identity]
        engine.balance = 123.
        study.boundary('disconnect', BASE+timedelta(seconds=20))
        self.assertEqual(engine.balance, 123.)
        self.assertEqual(len(engine.market.features.bars), 0)
        self.assertEqual(engine.market.complete_from, BASE+timedelta(minutes=1))

    def test_no_entries_outside_rth_and_unverified_calendar(self):
        study = self.study()
        before = event(1, -3600)
        self.assertFalse(study.accept(before, before.received_at))
        with patch.object(study.calendar, 'session') as session:
            session.return_value.verified = False
            e = event(2, 0)
            self.assertFalse(study.accept(e, e.received_at))
        self.assertFalse(study.engines[SPEC.identity].journal.trades())

    def test_stop_with_open_position_is_censored_not_forced_liquidation(self):
        study = self.study()
        study.engines[SPEC.identity].position = {'remaining': 1, 'entry': 23000., 'side': 1}
        result = study.report(final=True)['candidates'][0]
        self.assertEqual(result['status'], 'censored')
        self.assertIsNone(result['metrics'])
        self.assertEqual(result['trades'], [])

    def test_out_of_order_does_not_enter_engine(self):
        study = self.study()
        e = event(1, 5)
        study.accept(e, e.received_at)
        e = event(2, 4)
        self.assertFalse(study.accept(e, e.received_at))
        self.assertEqual(study.boundaries[-1]['reason'], 'out_of_order')

    def test_nonempty_tick_paper_replay_preserves_fills_costs_and_account_gates(self):
        left, right = self.study(), self.study()
        for i in range(1200):
            minute, second = divmod(i, 30)
            offset = 0 if second < 5 else -2 if second < 10 else 6
            e = event(i+1, i*2, 23000.+minute*6+offset)
            left.accept(e, e.received_at)
            # The recorded event and recorded consumer time are replay inputs.
            data = e.metadata()
            data.pop('event_id')
            right.accept(TradeEvent(**data), e.received_at.isoformat())
        a, b = (study.report(final=True)['candidates'][0] for study in (left, right))
        self.assertEqual(len(a['trades']), 2)
        self.assertEqual(a['metrics'], b['metrics'])
        self.assertEqual(a['observations'], b['observations'])
        self.assertEqual(a['equity_curve'], b['equity_curve'])
        self.assertEqual(a['metrics']['decisions']['blocked'], 22)
        for trade_a, trade_b in zip(a['trades'], b['trades']):
            for key in ('entry', 'opened', 'closed', 'net', 'fees', 'quantity', 'fills'):
                self.assertEqual(trade_a[key], trade_b[key])

    def test_mock_stream_run_finalizes_and_replays_without_credentials_or_orders(self):
        class FakeStream:
            def __init__(self, client, contract, on_print, status, fault, on_disconnect, on_epoch):
                self.on_print, self.on_epoch = on_print, on_epoch

            def run(self):
                self.on_epoch()
                self.on_print(Print(BASE, 23000., 1))
                self.on_print(Print(BASE, 23000.25, 1))

            def stop(self):
                pass

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = Path(__file__).resolve().parents[1]
            shutil.copytree(source/'config', root/'config')
            with patch('pilot.forward_live.ROOT', root), \
                    patch('pilot.forward_live.collect_credentials', return_value=('fake', 'fake')), \
                    patch('pilot.forward_live.MarketOnlyClient') as client, \
                    patch('pilot.forward_live.TradeStream', FakeStream), \
                    patch('pilot.forward_live.utcnow', return_value=BASE), patch('builtins.print'):
                client.return_value.select_mnq.return_value = {
                    'id': 'CON.F.US.MNQ.Z26', 'name': 'MNQZ6', 'tickSize': .25, 'tickValue': .5}
                self.assertEqual(run_forward(['--max-events', '3', '--session', 'all']), 0)
            run = next((root/'reports').iterdir())
            original = json.loads((run/'FINAL.json').read_text())
            rebuilt = replay(run)
            self.assertEqual(original, rebuilt)
            self.assertEqual(original['accepted_prints'], 2)
            self.assertEqual(original['paper_session'], 'all')
            self.assertEqual(len(original['candidates']), 18)
            with (run/'inputs.jsonl').open('a') as out:
                out.write('{}\n')
            with self.assertRaisesRegex(ValueError, 'ledger changed'):
                replay(run)

    def test_extended_session_generates_evening_paper_trades_with_account_limits(self):
        cfg = paper_config(Config(), 'all', 'scalp')
        start = stamp('2026-10-05T00:00:00Z')
        study = ForwardStudy(cfg, [SPEC], 'CON.F.US.MNQ.Z26', start)
        self.addCleanup(study.close)
        for i in range(1200):
            minute, second = divmod(i, 30)
            offset = 0 if second < 5 else -2 if second < 10 else 6
            at = start+timedelta(seconds=i*2)
            e = TradeEvent(study.contract, 'evening', i+1, at, at, 23000.+minute*6+offset, 1)
            study.accept(e, at)
        report = study.report(final=True)
        self.assertEqual(report['paper_session'], 'all')
        self.assertFalse(study.engines[SPEC.identity].independent_trials)
        self.assertEqual(report['candidates'][0]['metrics']['trades'], 2)
        self.assertEqual(report['candidates'][0]['metrics']['decisions']['blocked'], 22)
        # Missing 18:00 anchor is not inferred from a later start.
        self.assertNotEqual(study.engines[SPEC.identity].market.features.vwap_first, cfg.vwap_anchor(start))

    def test_extended_session_still_honors_maintenance_and_blackouts(self):
        cfg = paper_config(Config(), 'all', 'scalp')
        self.assertFalse(cfg.entry_allowed(stamp('2026-10-05T21:15:00Z')))
        at = stamp('2026-10-05T00:30:00Z')
        cfg.blackouts = [{'start': at.isoformat(), 'end': (at+timedelta(minutes=5)).isoformat()}]
        self.assertFalse(cfg.entry_allowed(at))


if __name__ == '__main__':
    unittest.main()

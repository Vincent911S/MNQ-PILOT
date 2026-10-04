import csv
from dataclasses import asdict, replace
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.backtest import CandleMarket
from pilot.domain import Config, stamp
from pilot.market import Bar
from pilot.research_strategies import (Observation, Variant, build_tapes, observe,
                                       signal_for, variants)
from pilot.sessions import paper_config
from pilot.strategy_search import evaluate, partitions, run_search, shortlist

BASE = stamp('2026-09-01T13:30:00Z')


def bars(count=50, start=BASE):
    return [Bar((start+timedelta(minutes=i)).isoformat(), 23000+i, 23002+i,
                22998+i, 23001+i, 100) for i in range(count)]


def spec(family='channel_breakout'):
    return Variant(family, 5, 0., 1., 2.5, 'both')


class StrategySearchTests(unittest.TestCase):
    def setUp(self):
        self.cfg = paper_config(Config(), 'ny', 'scalp')

    def test_grid_is_bounded_unique_and_all_axes_are_declared(self):
        grid = variants()
        self.assertEqual(len(grid), 3456)
        self.assertEqual(len({s.identity for s in grid}), 3456)
        self.assertEqual(len({s.entry_key for s in grid}), 72)
        with self.assertRaises(ValueError):
            replace(spec(), reward_risk=float('nan'))

    def test_prefix_causality_and_gap_rewarm(self):
        data = bars(70)
        selected = [spec('ema_pullback'), spec('channel_breakout')]
        short = build_tapes(data[:35], self.cfg, selected)
        long = build_tapes(data, self.cfg, selected)
        cutoff = (BASE+timedelta(minutes=35)).isoformat()
        for key in short:
            self.assertEqual(short[key], {t: o for t, o in long[key].items() if t <= cutoff})
        gap = build_tapes(data[:20]+data[30:35], self.cfg, selected)
        for tape in gap.values():
            self.assertFalse(any(stamp(t) > BASE+timedelta(minutes=30) for t in tape))

    def test_complete_opening_window_required(self):
        data = bars(25)
        data[-2] = replace(data[-2], close=23004, low=23003)
        data[-1] = replace(data[-1], close=23030, high=23031)
        market = CandleMarket(self.cfg)
        for b in data:
            market.append_bar(b)
        found = observe(market, 'opening_breakout', 5, 0.)
        self.assertIsNotNone(found)
        self.assertEqual(found.side, 1)
        # A gap resets the shared market; the lost 09:30 window cannot be inferred.
        tapes = build_tapes(data[:2]+data[3:], self.cfg, [spec('opening_breakout')])
        self.assertFalse(tapes[spec('opening_breakout').entry_key])

    def test_each_new_family_emits_a_causal_hypothesis(self):
        for family, expected in [('channel_breakout', 1), ('ema_pullback', 1),
                                 ('opening_reversal', -1), ('vwap_reversion', -1),
                                 ('band_reversion', -1)]:
            with self.subTest(family=family):
                data = bars(25)
                if family == 'channel_breakout':
                    data[-1] = replace(data[-1], close=23035, high=23036)
                elif family == 'ema_pullback':
                    data[-1] = replace(data[-1], open=23022, close=23025, low=23015)
                elif family == 'opening_reversal':
                    data[-1] = replace(data[-1], close=23004, low=23003)
                else:
                    data = [Bar(b.timestamp, 23000+(-1)**i, 23003, 22997,
                                23000+(-1)**i, 100) for i, b in enumerate(data)]
                    data[-1] = Bar(data[-1].timestamp, 23016, 23017, 23014, 23015, 1)
                market = CandleMarket(self.cfg)
                for b in data:
                    market.append_bar(b)
                result = observe(market, family, 5, 0.)
                self.assertIsNotNone(result)
                self.assertEqual(result.side, expected)
                self.assertEqual(stamp(result.timestamp), stamp(data[-1].timestamp)+timedelta(minutes=1))

    def test_vwap_reversion_rejects_partial_anchor(self):
        market = CandleMarket(self.cfg)
        for b in bars(25)[1:]:
            market.append_bar(b)
        self.assertIsNone(observe(market, 'vwap_reversion', 5, 0.))

    def test_signal_preserves_timing_units_direction_and_cost_sensitive_geometry(self):
        o = Observation((BASE+timedelta(minutes=20)).isoformat(), 1, 23000, 4, 22999, 2.)
        signal = signal_for(o, spec())[0]
        self.assertEqual(signal.timestamp, o.timestamp)
        self.assertEqual(signal.stop, 22996)
        self.assertEqual(signal.target, 23010)
        self.assertEqual(signal.features, [])
        self.assertEqual(signal.setup_context['order_flow'], 'unavailable')
        self.assertEqual(signal_for(o, replace(spec(), direction='short')), [])

    def test_shared_engine_fills_next_bar_and_charges_costs(self):
        data = bars(6)
        # Inject a known causal candidate; charge slippage at the next bar open.
        ts = (BASE+timedelta(minutes=5)).isoformat()
        data[5] = Bar(data[5].timestamp, 23005, 23030, 23004, 23020, 100)
        tape = {ts: Observation(ts, 1, 23005, 4, 23004, 1.)}
        result = evaluate(data, self.cfg, spec(), tape)
        self.assertTrue(result['account_path_valid'])
        self.assertEqual(result['metrics']['trades'], 1)
        trade = result['trades'][0]
        self.assertEqual(trade['opened'], data[5].timestamp)
        self.assertEqual(trade['entry'], 23005.5)
        self.assertGreater(trade['fees'], 0)
        self.assertTrue(trade['model_version'].startswith('offline-family-grid-v1/'))
        self.assertEqual(len(result['observations']), 1)
        self.assertEqual(result['evaluation_mode'], 'legacy_account_limits')

    def test_gap_open_position_is_censored_not_filled(self):
        data = bars(8)
        ts = (BASE+timedelta(minutes=5)).isoformat()
        tape = {ts: Observation(ts, 1, 23005, 4, 23004, 1.)}
        result = evaluate(data[:6]+data[7:], self.cfg, spec(), tape)
        self.assertFalse(result['account_path_valid'])
        self.assertIsNone(result['metrics'])
        self.assertEqual(result['censoring'][0]['reason'], 'gap_with_open_exposure')
        self.assertEqual(result['trades'], [])

    def test_end_open_exposure_is_censored_and_no_end_mark_fill(self):
        data = bars(6)
        ts = (BASE+timedelta(minutes=5)).isoformat()
        result = evaluate(data, self.cfg, spec(), {ts: Observation(ts, 1, 23005, 4, 23004, 1.)})
        self.assertEqual(result['censoring'][0]['reason'], 'end_with_open_exposure')
        self.assertIsNone(result['metrics'])

    def test_selection_ignores_later_results_and_censored_trials(self):
        def row(identity, net, trades=3):
            return {'variant': asdict(spec()), 'variant_id': identity,
                    'metrics': {'trades': trades, 'extra_2_ticks_each_side_net': net,
                                'max_sampled_equity_drawdown': 10, 'net': net}}
        low, high = row('a', 50), row('b', 100)
        low['confirmation'] = {'net': 1e9}
        self.assertEqual(shortlist([low, high], 1)[0]['variant_id'], 'b')
        self.assertEqual(shortlist([row('c', 1e9, 2)]), [])
        self.assertEqual(shortlist([{'variant': asdict(spec()), 'metrics': None}]), [])

    def test_run_freezes_plan_and_shortlist_preserves_source_and_refuses_overwrite(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root/'bars.csv'
            with path.open('w', newline='') as f:
                w = csv.writer(f)
                w.writerow(['timestamp', 'open', 'high', 'low', 'close', 'volume'])
                for b in bars(25)+bars(25, BASE+timedelta(days=1)):
                    w.writerow([b.timestamp, b.open, b.high, b.low, b.close, b.volume])
            original = path.read_bytes()
            cfg_before = asdict(self.cfg)
            original_evaluate = evaluate
            def checked(data, cfg, variant, tape):
                self.assertTrue((root/'run'/'plan.json').exists())
                if stamp(data[0].timestamp).date() == (BASE+timedelta(days=1)).date():
                    self.assertTrue((root/'run'/'shortlist.json').exists())
                return original_evaluate(data, cfg, variant, tape)
            with patch('pilot.strategy_search.evaluate', side_effect=checked):
                result = run_search(path, root/'run', self.cfg, ['2026-09-01'], ['2026-09-02'],
                                    progress=lambda _: None, specs=[spec()])
            self.assertEqual(result['trials'], 1)
            self.assertEqual(result['promotion_eligible'], 0)
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(asdict(self.cfg), cfg_before)
            with self.assertRaises(FileExistsError):
                run_search(path, root/'run', self.cfg, ['2026-09-01'], ['2026-09-02'], specs=[spec()])
            with self.assertRaises(ValueError):
                partitions(path, ['2026-09-02'], ['2026-09-01'])
            with patch('pilot.strategy_search.evaluate', side_effect=RuntimeError('synthetic failure')):
                failed = run_search(path, root/'failed', self.cfg, ['2026-09-01'], ['2026-09-02'],
                                    progress=lambda _: None, specs=[spec()])
            self.assertEqual(failed['failed'], 1)
            ledger = json.loads((root/'failed'/'trials.jsonl').read_text())
            self.assertEqual(ledger['status'], 'failed')
            self.assertEqual(ledger['error'], 'synthetic failure')


if __name__ == '__main__':
    unittest.main()

from datetime import datetime, timedelta, timezone
import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest

from pilot.desk_quant import directional_balance, strategy_research, research_snapshot
from pilot.server import App, ROOT

NOW = datetime(2026, 10, 2, 18, 1, tzinfo=timezone.utc)


def frame():
    return {'current': True, 'recorded_status': 'current', 'price': 101,
            'event_time': NOW.isoformat(), 'received_at': NOW.isoformat(),
            'evaluated_at': NOW.isoformat(), 'expires_at': (NOW + timedelta(seconds=10)).isoformat(),
            'chart_bar_anchor': (NOW - timedelta(minutes=1)).isoformat(),
            'bars': [{'timestamp': (NOW - timedelta(minutes=1)).isoformat(), 'open': 100, 'close': 100}],
            'observations': {'technical': {'features': [
                {'name': 'session_vwap', 'status': 'ready', 'value': 100, 'units': 'points'},
                {'name': 'ema5', 'status': 'ready', 'value': 99, 'units': 'points'},
                {'name': 'ema9', 'status': 'ready', 'value': 100, 'units': 'points'},
            ]}}}


def trades(count=40, value=None):
    rows = []
    for index in range(count):
        closed = NOW - timedelta(days=30 - index // 2, minutes=index % 2)
        rows.append({'id': str(index), 'source': 'shadow', 'strategy': 'Example', 'paper_session': 'ny',
                     'model_version': 'baseline', 'net': value if value is not None else 50 if index % 3 else -60,
                     'quantity': 1, 'risk': 100, 'opened': (closed - timedelta(minutes=5)).isoformat(),
                     'closed': closed.isoformat()})
    return rows


class DirectionalBalanceTests(unittest.TestCase):
    def test_three_equal_components_neutral_and_no_trading_authority(self):
        result = directional_balance(frame(), as_of=NOW)
        self.assertEqual(result['status'], 'ready')
        self.assertEqual(sum(result[key] for key in ('bullish_pct', 'bearish_pct', 'neutral_pct')), 100)
        self.assertEqual(result['coverage_pct'], 100)
        self.assertFalse(result['controls_trading'])
        self.assertFalse(result['news_included'])
        self.assertEqual([v['direction'] for v in result['components']], ['bullish', 'bearish', 'neutral'])

    def test_missing_stale_future_and_invalidated_do_not_show_percentages(self):
        for time in (NOW - timedelta(microseconds=1), NOW + timedelta(seconds=10)):
            result = directional_balance(frame(), as_of=time)
            self.assertIsNone(result['bullish_pct']); self.assertNotEqual(result['status'], 'ready')
        data = frame(); data['observations']['technical']['features'][0]['status'] = 'warming_up'
        result = directional_balance(data, as_of=NOW)
        self.assertEqual(result['coverage_pct'], 66.67); self.assertIsNone(result['bullish_pct'])
        data['recorded_status'] = 'invalidated'
        self.assertEqual(directional_balance(data, as_of=NOW, historical=True)['status'], 'invalid')

    def test_archive_uses_recorded_time_and_forming_candles_are_rejected(self):
        data = frame(); data['current'] = False
        self.assertEqual(directional_balance(data, as_of=NOW)['status'], 'unavailable')
        self.assertEqual(directional_balance(data, as_of=NOW, historical=True)['status'], 'ready')
        data['bars'][-1]['timestamp'] = NOW.isoformat()
        self.assertIsNone(directional_balance(data, as_of=NOW, historical=True)['bullish_pct'])


class StrategyResearchTests(unittest.TestCase):
    def test_seeded_session_resampling_reproduces_results_without_mutating_inputs(self):
        rows = trades(); before = copy.deepcopy(rows)
        first = strategy_research(rows, source='shadow', as_of=NOW)
        self.assertEqual(first, strategy_research(list(reversed(rows)), source='shadow', as_of=NOW))
        self.assertEqual(rows, before)
        group = first['strategies'][0]; mc = group['monte_carlo']
        self.assertEqual(group['sessions'], 20); self.assertEqual(mc['simulations'], 1000)
        self.assertEqual(mc['status'], 'ready'); self.assertEqual(len(mc['paths']), 20)
        self.assertEqual(len(mc['bands']), 21)
        self.assertGreaterEqual(mc['max_drawdown']['p95'], mc['max_drawdown']['p05'])
        self.assertEqual(group['validation']['alpha'], 'not_established')

    def test_no_independent_drawdown_in_constant_positive_case_and_cost_stress_is_shared(self):
        result = strategy_research(trades(value=5), source='shadow', as_of=NOW)['strategies'][0]
        self.assertEqual(result['monte_carlo']['max_drawdown'], {'p05': 0, 'p50': 0, 'p95': 0})
        self.assertEqual(result['monte_carlo']['terminal_net']['p50'], 200)
        self.assertEqual(result['metrics']['extra_2_ticks_each_side_net'], 120)
        self.assertEqual(result['metrics']['average_r'], .05)

    def test_insufficient_data_and_invalid_future_gap_rows_are_explicit(self):
        rows = trades(20)
        rows[0]['data_gap'] = True; rows[1]['closed'] = (NOW + timedelta(days=1)).isoformat()
        rows[2]['net'] = float('nan'); rows[3]['quantity'] = 0
        report = strategy_research(rows, source='shadow', as_of=NOW)
        group = report['strategies'][0]
        self.assertEqual(group['excluded_trades'], 4)
        self.assertEqual(group['monte_carlo']['status'], 'insufficient_data')
        self.assertEqual(group['monte_carlo']['paths'], [])
        json.dumps(report, allow_nan=False)

    def test_sources_models_and_contracts_are_not_pooled(self):
        rows = trades()
        rows[0]['contract_id'] = 'MNQZ6'; rows[1]['model_version'] = 'another'
        rows[2]['source'] = 'demo'
        report = strategy_research(rows, source='shadow', as_of=NOW)
        self.assertEqual(len(report['strategies']), 3)
        self.assertEqual(report['excluded_trades'], 1)
        self.assertTrue(all(g['monte_carlo']['status'] == 'insufficient_data' for g in report['strategies']))

    def test_empty_and_resource_limit_do_not_silently_analyze_a_partial_sample(self):
        self.assertEqual(strategy_research([], source='demo', as_of=NOW)['status'], 'insufficient_data')
        report = strategy_research([{}] * 5001, source='shadow', as_of=NOW)
        self.assertEqual(report['status'], 'unavailable'); self.assertEqual(report['strategies'], [])

    def test_independent_and_account_ledgers_remain_separate(self):
        rows = trades()
        for index, row in enumerate(rows):
            row['evaluation_mode'] = 'independent_trials' if index % 2 else 'account_limits'
        groups = strategy_research(rows, source='shadow', as_of=NOW)['strategies']
        self.assertEqual(len(groups), 2)
        self.assertEqual({g['evaluation_mode'] for g in groups}, {'independent_trials', 'account_limits'})
        self.assertTrue(all(g['eligible_trades'] == 20 for g in groups))

    def test_read_only_app_snapshot_does_not_create_any_research_state(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); shutil.copy(ROOT / 'config.json', root / 'config.json')
            app = App(root)
            try:
                before = app.journal.db.total_changes
                report = research_snapshot(app)
                self.assertEqual(report['status'], 'insufficient_data')
                self.assertEqual(app.journal.db.total_changes, before)
                self.assertFalse((root / 'data' / 'visual-desk').exists())
            finally: app.close()


if __name__ == '__main__': unittest.main()

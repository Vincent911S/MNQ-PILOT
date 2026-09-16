import io
import json
import tempfile
import threading
import unittest
from datetime import timedelta
from dataclasses import asdict
from pathlib import Path
from unittest.mock import patch
from pilot.domain import Config
from pilot.diagnostics import outcome_metrics, trade_diagnostics
from pilot.backtest import run_backtest
from pilot.backtest_jobs import BacktestJobs
from pilot.sessions import paper_config
from pilot.historical import inspect_dataset
from pilot.scalps import scalp_signals, quality_rejection, NAMES
from pilot.credentials import collect_credentials
from test_scalps import market
from test_backtest import write_fixture, positioned, BASE
from pilot.market import Bar


class DiagnosticsTests(unittest.TestCase):
    def test_payoff_breakeven_and_flat_trades(self):
        rows=[{'net':v,'quantity':1,'risk':20} for v in [30,30,-20,0]]
        m=outcome_metrics(rows)
        self.assertEqual(m['win_rate'],.5)
        self.assertEqual(m['realized_payoff_ratio'],1.5)
        self.assertEqual(m['breakeven_decisive_win_rate'],.4)
        self.assertEqual(m['required_payoff_at_observed_win_rate'],.5)
        self.assertEqual(m['mean_net_r'],.5)
        self.assertEqual(m['extra_cost_net'],32)
        self.assertEqual(m['breakeven_trades'],1)
        self.assertLess(m['win_rate_wilson_95'][0],.5)
        self.assertGreater(m['win_rate_wilson_95'][1],.5)

    def test_empty_and_one_sided_samples_have_no_fabricated_payoff(self):
        for rows in [[],[{'net':4,'quantity':1}],[{'net':-4,'quantity':1}]]:
            m=outcome_metrics(rows)
            self.assertIsNone(m['realized_payoff_ratio'])
            self.assertIsNone(m['breakeven_decisive_win_rate'])
            json.dumps(m,allow_nan=False)

    def test_evening_session_bias_flag_uses_et_not_utc(self):
        row={'net':-2,'quantity':1,'strategy':'test','opened':'2026-08-03T22:10:00Z','fills':[{'reason':'Scalp time exit'}]}
        d=trade_diagnostics([row],[],{'paper_session':'all'})
        self.assertEqual(d['entry_hours_et'],{18:1})
        self.assertTrue(any('No entries' in n for n in d['notes']))
        self.assertTrue(any('More than half' in n for n in d['notes']))

    def test_ambiguous_bar_flag_preserves_adverse_fill(self):
        e=positioned();e.manage_bar(Bar(BASE.isoformat(),23000,23030,22970,23000,100))
        t=e.journal.trades()[0]
        self.assertTrue(t['ambiguous_exit_bar'])
        self.assertLess(t['net'],0)


class ExperimentTests(unittest.TestCase):
    def test_no_timer_in_every_profile_and_targets_vary(self):
        from pilot.scalps import PROFILES
        m=market();targets=[]
        for key in PROFILES:
            m.cfg.scalp_profile=key
            for signal in scalp_signals(m,m.cfg):
                self.assertEqual(signal.max_hold_seconds,0)
                self.assertFalse(signal.setup_context['score_is_probability'])
                targets.append(signal.target)
        self.assertGreater(len(set(targets)),1)

    def test_quality_checks_have_actionable_reasons(self):
        context={'close_location':.8,'stop_atr':1,'directional_vwap_distance_atr':1,
                 'directional_vwap_slope':.05,'trend_efficiency':.5,
                 'ema_separation_atr':.2,'fast_slope_atr':.2,'volume_ratio':2}
        self.assertIsNone(quality_rejection(NAMES[1],1,context))
        self.assertIn('volume',quality_rejection(NAMES[1],1,{**context,'volume_ratio':1.2}))
        self.assertIn('opposes',quality_rejection(NAMES[1],1,{**context,'directional_vwap_slope':-.05}))
        self.assertIn('directional market',quality_rejection(NAMES[2],1,context))

    def test_quality_reads_completed_bars_only(self):
        m=market();m.cfg.scalp_profile='quality';before=scalp_signals(m,m.cfg)
        m.current=Bar(m.last.timestamp.isoformat(),23000,90000,1,29000,999999)
        self.assertEqual(before,scalp_signals(m,m.cfg))

    def test_comparison_keeps_baseline_and_never_mutates_live_config(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'input.csv';write_fixture(path)
            jobs=BacktestJobs(root)
            jobs.import_csv({'kind':'bars','csv':path.read_text(),'name':'fixture.csv'})
            jobs.thread.join(10);identity=jobs.job['dataset_id']
            cfg=Config();before=asdict(cfg)
            jobs.run({'dataset':identity,'model':'ema','profile':'compare_profiles','session':'all'},cfg)
            jobs.thread.join(10);self.assertEqual(jobs.job['status'],'complete',jobs.job)
            report=jobs.report(jobs.job['report_id'])
            self.assertEqual(report['experiment_count'],6)
            self.assertEqual(asdict(cfg),before)
            results=report['results'];self.assertEqual(len({x['engine_sha256'] for x in results}),1)
            self.assertTrue(all(x['settings']['max_losing_trades']==2 for x in results))
            standalone=run_backtest(path,inspect_dataset(path,'bars'),paper_config(cfg,'all','scalp'),'ema',threading.Event(),lambda *args:None)
            self.assertEqual(results[0]['metrics'],standalone['metrics'])
            reasons=[d['reason'] for r in results[1:] for d in r['decisions']]
            self.assertTrue(any(s.startswith('Quality filter:') for s in reasons))
            self.assertFalse((root/'data'/'candidate-model.json').exists())

    def test_bad_profile_rejected(self):
        with self.assertRaisesRegex(ValueError,'profile'):
            run_backtest(None,{'kind':'bars'},paper_config(Config(),'all'),'ema',None,None,profile='unknown')

    def test_mac_uses_confirmed_terminal_login_path(self):
        with patch('pilot.credentials.sys.platform','darwin'),patch('pilot.credentials.console_credentials',return_value=('user','secret')) as prompt,patch('sys.stdout',new_callable=io.StringIO) as out:
            self.assertEqual(collect_credentials(),('user','secret'))
            prompt.assert_called_once()
            self.assertNotIn('secret',out.getvalue())


if __name__=='__main__':unittest.main()

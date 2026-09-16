import unittest
from datetime import timedelta
from pilot.domain import Print
from pilot.scalps import scalp_signals
from test_scalps import engine
from test_backtest import positioned,BASE
from pilot.market import Bar

class IndependentTests(unittest.TestCase):
    def test_previous_outcomes_do_not_change_next_trade_size_or_permission(self):
        for balance in (-10000,10000):
            e=engine();s=scalp_signals(e.market,e.cfg)[0];baseline,_=e.plan_signal(s)
            e.balance=balance;e.floor=9999;e.day_count=100;e.loss_count=100;e.day_locked=True
            e.last_entry_time=e.market.last.timestamp
            e.scan(e.market.last.timestamp)
            self.assertIsNotNone(e.pending)
            self.assertEqual(e.pending['quantity'],baseline['quantity']);self.assertEqual(e.pending['risk'],baseline['risk'])
            e.on_print(Print(e.market.last.timestamp+timedelta(seconds=1),e.market.last.price,10))
            self.assertIsNotNone(e.position);self.assertFalse(e.snapshot()['day_locked'])
    def test_long_losing_sequence_continues_but_individual_stops_exit(self):
        e=engine();s=scalp_signals(e.market,e.cfg)[0];plan,_=e.plan_signal(s);ts=e.market.last.timestamp
        e.balance=-5000
        for i in range(12):
            now=ts+timedelta(seconds=2*i+1)
            self.assertIsNone(e.entry_block(now))
            p,_=e.plan_signal(s);e.fill_entry(p,Print(now,p['entry'],10))
            e.on_print(Print(now+timedelta(seconds=1),p['stop']-1,10))
            self.assertIsNone(e.position);self.assertFalse(e.day_locked)
        trades=e.journal.trades();self.assertEqual(len(trades),12)
        self.assertTrue(all(t['fills'][0]['reason']=='Stop loss' for t in trades))
        self.assertTrue(all(t['evaluation_mode']=='independent_trials' for t in trades))
    def test_non_all_sessions_and_non_paper_sources_keep_account_limits(self):
        for session,source in [('asia','shadow'),('ny','shadow'),('all','demo'),('all','practice')]:
            e=engine();e.cfg.paper_session=session;e.source=source;e.loss_count=2
            self.assertFalse(e.independent_trials);self.assertIn('losing',e.entry_block(e.market.last.timestamp))
    def test_manual_pause_and_stale_data_still_block_independent_entries(self):
        e=engine();e.armed=False;self.assertIn('paused',e.entry_block(e.market.last.timestamp))
        e.armed=True;e.data_paused=True;self.assertIn('data feed',e.entry_block(e.market.last.timestamp))
    def test_candle_research_ignores_cash_floor_but_not_stop(self):
        e=positioned();e.balance=-10000
        e.manage_bar(Bar(BASE.isoformat(),23000,23002,22999,23001,100));self.assertIsNotNone(e.position)
        e.manage_bar(Bar((BASE+timedelta(minutes=1)).isoformat(),23001,23001,22980,22990,100))
        self.assertEqual(e.journal.trades()[0]['fills'][0]['reason'],'Stop loss')

if __name__=='__main__':unittest.main()

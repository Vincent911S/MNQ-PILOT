from dataclasses import replace
from datetime import timedelta
import queue
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pilot.market_data import TradeEvent
from pilot.practice_policy import PracticeFault, entry_plan
from pilot.practice_entry_diagnostics import gate_reason
from pilot.practice_smoke_feed import FeedError
import test_practice_team as fixtures
from test_practice_candidate import NOW, prices


class EventClockTests(unittest.TestCase):
    def setUp(self):
        fixtures.TeamTests.setUp(self)
        self.at, self.mono = NOW, 0.
        self.run.clock = lambda: self.at
        self.run.monotonic = lambda: self.mono
        self.feed.events = queue.Queue(maxsize=10000)
        self.feed.fault = False

    def event(self, seq=1, lead=.068):
        return TradeEvent(fixtures.POLICY_TEAM.contract_id,'clock-test',seq,
                          NOW,NOW+timedelta(seconds=lead),23000.,1,-1)

    def test_observed_clock_leads_hold_fifo_until_due_without_rewriting_identity(self):
        for lead in (.067833,.061995,.055673):
            first, second = self.event(1,lead), self.event(2,lead)
            self.feed.events.put(first);self.feed.events.put(second)
            self.at,self.mono=NOW,0.
            with patch.object(self.run,'consume') as consume:
                self.run.drain_events();consume.assert_not_called()
                self.assertEqual(self.feed.events.qsize(),1)
                self.at=first.timestamp;self.mono=lead
                self.run.drain_events()
                self.assertEqual([c.args[0] for c in consume.call_args_list],[first,second])
                self.run.drain_events();self.assertEqual(consume.call_count,2)
            self.assertIsNone(self.run.clock_pending)

    def test_clock_wait_does_not_produce_signal_or_dispatch_before_due(self):
        event=self.event();self.feed.events.put(event)
        market=SimpleNamespace(receipt=None,identity=None,closed_batch=True,features=SimpleNamespace(bars=[]),
            update=lambda _:None)
        market.signals=lambda _: [replace(fixtures.team_signal(2),timestamp=market.receipt.isoformat())]
        self.run.market=market;self.run.execute=True
        with patch.object(self.run,'dispatch') as dispatch:
            self.run.drain_events();dispatch.assert_not_called()
            self.at=event.timestamp;self.mono=.068
            self.run.drain_events();dispatch.assert_called_once()
            self.assertEqual(dispatch.call_args.args[0].timestamp,event.timestamp.isoformat())
            self.assertEqual(self.run.last_event,event)
            self.assertEqual(self.run.entries,0)  # transport was mocked, no fill claim

    def test_complete_opposing_batch_is_still_discarded_at_clock_release(self):
        event=self.event();self.feed.events.put(event)
        market=SimpleNamespace(receipt=None,identity=None,closed_batch=True,features=SimpleNamespace(bars=[]),update=lambda _:None)
        market.signals=lambda _: [replace(fixtures.team_signal(i,side),timestamp=market.receipt.isoformat())
                                   for i,side in ((0,-1),(1,1))]
        self.run.market=market;self.run.execute=True
        with patch.object(self.run,'dispatch') as dispatch:
            self.run.drain_events();self.at=event.timestamp;self.mono=.068;self.run.drain_events()
            dispatch.assert_not_called()
        self.assertEqual(self.run.events[-1]['reason'],'OPPOSING_ELIGIBLE_SIGNALS')

    def test_clock_stall_or_excessive_future_time_halts_without_processing(self):
        for lead, stall in ((1.001,False),(.1,True)):
            self.run.clock_pending=None;self.at=NOW;self.mono=0.
            self.feed.events.put(self.event(lead=lead))
            with patch.object(self.run,'consume') as consume:
                if stall:
                    self.run.drain_events();self.mono=1.01
                with self.assertRaises(PracticeFault):self.run.drain_events()
                consume.assert_not_called()

    def test_waiting_event_cannot_escape_stop_fault_or_uncertainty(self):
        event=self.event();self.feed.events.put(event);self.run.drain_events()
        self.at=event.timestamp;self.mono=.068
        for target,field in ((self.run,'stop_requested'),(self.run,'uncertain'),(self.feed,'fault')):
            setattr(target,field,True)
            with patch.object(self.run,'consume') as consume:
                self.run.drain_events();consume.assert_not_called()
            setattr(target,field,False)
        self.assertEqual(self.run.state()['event_clock']['pending_identity'],event.metadata())

    def test_delayed_old_receipt_still_invalidates_coverage(self):
        self.feed.events.put(self.event(lead=-3))
        self.at=NOW+timedelta(seconds=3)
        with patch.object(self.run,'evaluate_signals') as evaluate:
            self.run.drain_events();evaluate.assert_not_called()
        self.assertEqual(self.run.warm_start['reason'],'LIVE_CONTINUITY_RESET')

    def test_revalidation_quote_drift_blocks_before_intent_without_stopping(self):
        signal=fixtures.team_signal(2)
        plan=entry_plan(self.run.policy,signal,prices(),self.run.path,NOW)
        self.feed.snapshot=lambda: (_ for _ in ()).throw(FeedError('Stale or future market observation'))
        self.run.execute=True
        with patch.object(self.api,'mutate') as mutate:
            self.run.dispatch(signal,plan);mutate.assert_not_called()
        self.assertEqual(self.run.events[-1]['reason'],'MARKET_TIME_NOT_FRESH')
        self.assertIsNone(self.run.active);self.assertFalse(self.j.used)
        self.assertFalse(self.run.stop_requested)

    def test_specific_gate_codes_do_not_expose_arbitrary_exception_text(self):
        self.run.evaluate_signals([replace(fixtures.team_signal(2),timestamp=(NOW+timedelta(seconds=.068)).isoformat())],NOW)
        self.assertEqual(self.run.events[-1]['reason'],'SIGNAL_TIME_NOT_ELIGIBLE')
        self.assertEqual(gate_reason(ValueError('private-secret')),'ENTRY_VALIDATION_REJECTED')


if __name__=='__main__':unittest.main()

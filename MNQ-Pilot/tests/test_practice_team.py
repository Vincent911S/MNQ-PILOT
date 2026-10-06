from dataclasses import replace
from datetime import timedelta
from itertools import permutations
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pilot.domain import Config
from pilot.market_data import TradeEvent
from pilot.market import Bar
from pilot.practice_startup import apply_warmup
from pilot.practice_startup import warm_start_run
from pilot.practice_candidate_feed import CandidateFeed
from pilot.practice_warmup import PracticeWarmupBar
from pilot.practice_candidate import CandidateRun
from pilot.practice_candidate_client import CandidateClient
from pilot.practice_policy import entry_plan, reconcile_round_trip
from pilot.practice_records import RunJournal
from pilot.practice_team import TEAM, TeamMarket, required_minutes
from pilot.sessions import paper_config
from test_practice_candidate import NOW, POLICY, SPEC, signal, prices, path, snapshot


POLICY_TEAM = replace(POLICY, experiment='three-candidate')


def team_signal(index, side=-1):
    spec = TEAM[index]
    return replace(signal(), side=side, stop=23000. - side * 4,
                   target=23000. + side * 4 * spec.reward_risk,
                   setup_context={'variant_id': spec.identity})


class TeamTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(); self.addCleanup(temp.cleanup)
        self.j = RunJournal(Path(temp.name), POLICY_TEAM, 'preview', clock=lambda: NOW)
        self.addCleanup(self.j.close)
        self.api = CandidateClient('test', 'test', POLICY_TEAM)
        self.feed = SimpleNamespace(snapshot=prices)
        self.run = CandidateRun(self.api, POLICY_TEAM, self.j, self.feed,
            paper_config(Config(), 'all', 'scalp'), SPEC, path(), 150000.,
            clock=lambda: NOW, monotonic=lambda: 0)
        self.run.last_read = NOW
        self.run.entry_snapshot = {'account': {'balance': 150000.},
                                  'orders': [], 'trades': [], 'open': [], 'positions': []}

    def test_priority_independent_of_signal_order(self):
        for batch in permutations([team_signal(i) for i in range(3)]):
            self.run.last_signals.clear()
            with patch.object(self.run, 'dispatch') as dispatch:
                self.run.execute = True
                self.run.evaluate_signals(batch, NOW)
                self.assertEqual(dispatch.call_args.args[1]['candidate_id'], TEAM[0].identity)
                self.assertEqual(dispatch.call_count, 1)

    def test_opposing_eligible_signals_block_entire_batch(self):
        self.run.execute = True
        with patch.object(self.run, 'dispatch') as dispatch:
            self.run.evaluate_signals([team_signal(0), team_signal(1, 1)], NOW)
            dispatch.assert_not_called()
        self.assertEqual(self.run.events[-1]['reason'], 'OPPOSING_ELIGIBLE_SIGNALS')

    def test_ineligible_opposition_does_not_suppress_eligible_signal(self):
        self.run.execute = True
        stale = replace(team_signal(1, 1), timestamp=(NOW-timedelta(seconds=3)).isoformat())
        with patch.object(self.run, 'dispatch') as dispatch:
            self.run.evaluate_signals([stale, team_signal(2)], NOW)
            self.assertEqual(dispatch.call_args.args[1]['candidate_id'], TEAM[2].identity)

    def test_lock_set_before_transport_and_uncertain_outcome_blocks_other_candidate(self):
        self.run.execute = True
        def uncertain(*args):
            self.assertEqual(self.run.active['plan']['candidate_id'], TEAM[1].identity)
            raise OSError('mock uncertainty')
        with patch.object(self.api, 'mutate', side_effect=uncertain) as dispatch:
            with self.assertRaises(OSError):
                self.run.evaluate_signals([team_signal(1, 1)], NOW)
            self.run.evaluate_signals([team_signal(0), team_signal(2)], NOW)
            self.assertEqual(dispatch.call_count, 1)
        self.assertIsNone(self.run.active['id'])
        self.assertTrue(all(self.run.candidate_state[TEAM[i].identity]['last_reason'] ==
                            'POSITION_OR_STOP_ACTIVE' for i in (0, 2)))

    def test_suppressed_signal_is_discarded_after_unlock(self):
        self.run.active = {'plan': {'candidate_id': TEAM[0].identity}}
        self.run.evaluate_signals([team_signal(1)], NOW)
        self.run.active = None; self.run.execute = True
        with patch.object(self.run, 'dispatch') as dispatch:
            self.run.evaluate_signals([team_signal(1)], NOW)
            dispatch.assert_not_called()
            fresh = replace(team_signal(1), timestamp=(NOW+timedelta(seconds=1)).isoformat())
            self.run.evaluate_signals([fresh], NOW+timedelta(seconds=1))
            dispatch.assert_called_once()

    def test_shared_entry_loss_and_daily_limits_apply_to_all(self):
        for limits in ({'entries': 3}, {'losses': 2}, {'day_net': -1000}, {'net': -1800}):
            for index in range(3):
                with self.assertRaises(ValueError):
                    entry_plan(POLICY_TEAM, team_signal(index), prices(), {**path(), **limits}, NOW)

    def test_long_payload_signed_stop_and_selected_candidate_binding(self):
        plan = entry_plan(POLICY_TEAM, team_signal(1, 1), prices(), path(), NOW)
        payload = POLICY_TEAM.payload(plan['entry'], plan['stop_ticks'], plan['target_ticks'],
            'pilot-candidate-test', plan['quantity'], candidate_id=TEAM[1].identity, side=1)
        self.assertEqual((payload['side'], payload['stopLossBracket']['ticks'],
                          payload['takeProfitBracket']['ticks']), (0, -16, 48))
        self.api.entry_payload = payload
        # Matching payload alone cannot impersonate the selected candidate.
        with self.assertRaises(ValueError):
            self.api.mutate(self.j, 'Order/place', payload)
        self.assertFalse(self.j.used)
        for spec in (TEAM[0], TEAM[2]):
            with self.assertRaises(ValueError):
                POLICY_TEAM.payload(23000.,16,48,'pilot-candidate-test',10,
                                    candidate_id=spec.identity,side=1)

    def test_fractional_target_ticks_follow_frozen_signal_rounding(self):
        for stop_ticks in (9,17):
            target_ticks=int(stop_ticks*2.5)
            s=replace(team_signal(0),stop=23000.+stop_ticks*.25,target=23000.-target_ticks*.25)
            plan=entry_plan(POLICY_TEAM,s,prices(),path(),NOW)
            payload=POLICY_TEAM.payload(23000.,plan['stop_ticks'],plan['target_ticks'],
                                       'pilot-candidate-test',10)
            self.assertEqual(payload['takeProfitBracket']['ticks'],-target_ticks)
            with self.assertRaises(ValueError):
                POLICY_TEAM.payload(23000.,stop_ticks,target_ticks+1,'pilot-candidate-test',10)

    def test_long_protection_and_flat_reconciliation_keep_owner(self):
        plan = entry_plan(POLICY_TEAM, team_signal(1,1), prices(), path(), NOW)
        def long_snapshot(flat=False):
            s = snapshot(flat)
            for row in s['orders'] + s['trades']:
                row['side'] = 1 - row['side']
                for key in ('filledPrice','limitPrice','stopPrice','price'):
                    if row.get(key) is not None:
                        row[key] = 46000. - row[key]
            # EMA uses 3R rather than the original Band 2.5R fixture.
            s['orders'][2]['limitPrice'] = 23012.
            if flat:
                s['orders'][2]['filledPrice'] = s['trades'][1]['price'] = 23012.
                s['trades'][1]['profitAndLoss'] = 240.
                s['account']['balance'] = 150227.80
            else:
                s['positions'][0]['type'] = 1
            return s
        self.run.active = {'plan':plan,'tag':'pilot-candidate-test','id':1,'sent':0,
            'start_balance':150000.,'fill_at':None,'protection_seen':False,
            'settling_at':None,'flat_reads':0}
        self.run.prices = {'bid':23000.,'ask':23000.25}
        self.run.observe(long_snapshot())
        self.assertEqual((self.run.position['side'],self.run.position['stop'],
                          self.run.position['target']), (1,22996.,23012.))
        self.assertEqual(self.run.state()['candidate_owner'], TEAM[1].identity)
        self.run.observe(long_snapshot(True))
        self.assertIsNotNone(self.run.active)
        self.run.observe(long_snapshot(True))
        self.assertIsNone(self.run.active)
        self.assertEqual(self.run.trades[0]['net'],227.80)
        self.assertEqual(self.run.trades[0]['candidate_id'],TEAM[1].identity)

    def test_per_candidate_minute_requirements(self):
        self.assertEqual([required_minutes(s) for s in TEAM], [16,60,16])
        self.run.market.features.bars.extend([None]*30)
        self.assertEqual([s['history_ready'] for s in self.run.candidate_progress()], [True,False,True])

    def test_connection_identity_change_cannot_continue_old_features(self):
        self.run.consume(TradeEvent(POLICY_TEAM.contract_id,'a',1,NOW,NOW,23000.,1,1))
        with self.assertRaisesRegex(ValueError,'identity'):
            self.run.consume(TradeEvent(POLICY_TEAM.contract_id,'b',2,NOW,NOW,23000.,1,1))

    def warm_context(self, count=90):
        rows = tuple(Bar((NOW-timedelta(minutes=i)).isoformat(),23000.,23004.,22996.,23000.,20)
                     for i in range(count,0,-1))
        return SimpleNamespace(seam=NOW,contract_id=POLICY_TEAM.contract_id,status='ready',rows=rows)

    def bootstrap_events(self, seconds=(-1,0,5)):
        return [TradeEvent(POLICY_TEAM.contract_id,'a',i+1,NOW+timedelta(seconds=t),
                    NOW+timedelta(seconds=t),23000.,1,1) for i,t in enumerate(seconds)]

    def test_warmup_separates_ohlcv_from_live_no_duplicates_or_entries(self):
        context = self.warm_context()
        with patch.object(self.run, 'dispatch') as dispatch:
            seeded, reason = apply_warmup(self.run,context,self.bootstrap_events())
            dispatch.assert_not_called()
        self.assertEqual((seeded,reason),(90,None))
        self.assertEqual(len(self.run.market.features.bars),90)
        self.assertEqual(self.run.market.current.timestamp,NOW.isoformat())
        self.assertEqual(self.run.market.current.volume,2)
        self.assertEqual(self.run.market.signals(self.run.cfg),[])
        self.run.market.update(self.bootstrap_events((60,))[0].to_print())
        self.assertEqual(len(self.run.market.features.bars),91)
        self.assertEqual(len({b.timestamp for b in self.run.market.features.bars}),91)

    def test_bootstrap_catchup_does_not_leave_an_old_signal(self):
        events = self.bootstrap_events(tuple(range(-1,63)))
        with patch.object(TeamMarket,'signals',side_effect=AssertionError('Catchup evaluated entries')):
            apply_warmup(self.run,self.warm_context(),events)
        self.assertFalse(self.run.market.closed_batch)
        self.assertEqual(self.run.market.signals(self.run.cfg),[])

    def test_missing_seam_or_live_gap_discards_seed(self):
        for events in ([],self.bootstrap_events((0,1)),self.bootstrap_events((-1,11))):
            seeded,reason=apply_warmup(self.run,self.warm_context(),events)
            self.assertEqual(seeded,0)
            self.assertIsNotNone(reason)
            self.assertFalse(self.run.market.features.bars)

    def test_bootstrap_invalid_history_or_contract_is_an_integrity_failure(self):
        for change in ({'contract_id':'other'}, {'rows':self.warm_context().rows[:-1]}):
            context=self.warm_context()
            for key,value in change.items():setattr(context,key,value)
            with self.assertRaises(ValueError):
                apply_warmup(self.run,context,self.bootstrap_events())

    def test_partial_history_does_not_claim_ema_ready(self):
        context=self.warm_context(30);context.status='partial'
        apply_warmup(self.run,context,self.bootstrap_events())
        self.assertEqual([s['history_ready'] for s in self.run.candidate_progress()],[True,False,True])

    def test_bootstrap_integration_records_receipts_and_immutable_history_without_orders(self):
        self.run.feed = CandidateFeed(self.api,POLICY_TEAM.contract_id,clock=lambda:NOW)
        self.run.feed.events.put(self.bootstrap_events((-1,))[0])
        context = self.warm_context()
        context.rows = tuple(PracticeWarmupBar(b.timestamp,b.open,b.high,b.low,b.close,b.volume)
                             for b in context.rows)
        context.failure_reason = None
        context.provenance_status = 'validated_completed_ohlcv'
        context.archive_manifest = ()
        def downloaded(*args, **kwargs):
            kwargs['on_wait']()
            self.run.feed.events.put(self.bootstrap_events((-1,0))[1])
            return context
        self.run.execute = True
        with patch('pilot.practice_warmup.load_practice_warmup',side_effect=downloaded), \
                patch.object(self.run,'dispatch') as dispatch:
            warm_start_run(self.run)
            dispatch.assert_not_called()
        self.assertEqual(self.run.warm_start['seeded_minutes'],90)
        self.assertEqual(self.run.sequence,2)
        self.assertEqual(self.j.receipt_count,2)
        self.assertFalse(self.j.used)
        self.assertEqual(self.run.phase,'observing')

    def test_bootstrap_status_has_no_entry_permission(self):
        self.run.execute = True
        self.run.phase = 'historical_warmup'
        self.assertFalse(self.run.state()['orders_enabled'])

    def test_old_single_candidate_policy_does_not_authorize_team(self):
        for index in (1,2):
            with self.assertRaises(ValueError):
                entry_plan(POLICY,team_signal(index),prices(),path(),NOW)

    def test_live_staleness_discards_seed_instead_of_weakening_freshness(self):
        self.run.warm_start = {'status':'ready','seeded_minutes':90}
        apply_warmup(self.run,self.warm_context(),self.bootstrap_events((-1,)))
        event=TradeEvent(POLICY_TEAM.contract_id,'a',5,NOW-timedelta(seconds=3),
                         NOW-timedelta(seconds=3),23000.,1,1)
        self.run.consume(event)
        self.assertFalse(self.run.market.features.bars)
        self.assertEqual(self.run.warm_start['status'],'invalidated')


if __name__ == '__main__':
    unittest.main()

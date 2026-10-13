from dataclasses import asdict, replace
from datetime import datetime, timezone, timedelta
from pathlib import Path
from types import SimpleNamespace
import copy
import json
import queue
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

from pilot.combined_practice_policy import CombinedPracticePolicy, CANDIDATE_ID
from pilot.combined_practice_feed import TokenHistoryClient, SharedCaptureFeed
from pilot.combined_practice_run import CombinedPracticeRun, PinnedRepository
from pilot.combined_practice_setup import validate_activation
from pilot.combined_shadow import CombinedShadow
from pilot.combined_policy import decide, VARIANTS
from pilot.domain import Config
from pilot.learned_data import write_json, sha256_file
from pilot.practice_policy import PracticeFault, PracticePolicy, account_path
from pilot.practice_records import RunJournal
from pilot.practice_smoke_feed import Prices
from pilot.sessions import paper_config

NOW = datetime(2026,10,13,2,tzinfo=timezone.utc)
POLICY = CombinedPracticePolicy(123, 'PRAC-V2-123-456', 'CON.F.US.MNQ.Z26')


class LearnedPracticeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_new_envelope_does_not_arm_legacy_and_cannot_raise_limits(self):
        self.assertFalse(POLICY.approved)
        with self.assertRaises(PracticeFault): PracticePolicy(**asdict(POLICY))
        for change in ({'trade_risk':500.}, {'max_entries':6}, {'duration_minutes':360},
                       {'candidate_id':'old'}, {'test_profile':'overnight-v1'}):
            with self.subTest(change=change), self.assertRaises(PracticeFault): replace(POLICY, **change)

    def test_signed_native_brackets_and_candidate_boundary(self):
        for side in (-1,1):
            p = POLICY.payload(100,24,60,'pilot-candidate-test',10,candidate_id=CANDIDATE_ID,side=side)
            self.assertEqual(p['stopLossBracket']['ticks'], -side*24)
            self.assertEqual(p['takeProfitBracket']['ticks'], side*60)
        with self.assertRaises(PracticeFault): POLICY.payload(100,24,60,'pilot-candidate-test',10)

    def test_history_client_cannot_read_accounts_reauthenticate_or_write(self):
        client=TokenHistoryClient('local-test-token', {'id':POLICY.contract_id})
        for route in ('Account/search','Order/place','Order/cancel','Position/closeContract','Auth/loginKey'):
            with self.subTest(route=route), self.assertRaises(ValueError): client.call(route,{})
        self.assertIsNone(client.username); self.assertIsNone(client.api_key)
        with patch.object(client,'_request',return_value={'bars':[]}) as transport:
            client.call('History/retrieveBars',{'contractId':POLICY.contract_id})
            self.assertEqual(transport.call_count,1)

    def test_activation_cannot_be_obtained_from_general_approval(self):
        with self.assertRaisesRegex(PracticeFault,'shadow must be reviewed'):
            validate_activation(self.root,{'policy':asdict(replace(POLICY,approved=True,prior_review_complete=True))})

    def test_shared_feed_owns_one_capture_and_preserves_account_token(self):
        account=SimpleNamespace(token='synthetic-account-token')
        feed=SharedCaptureFeed(account,{'id':POLICY.contract_id},self.root,seconds=300)
        started=threading.Event()
        observed={}
        def capture(client,path,**options):
            observed.update(client=client,path=path,options=options)
            started.set()
            self.assertTrue(options['stop_event'].wait(2))
            client.token=None  # The real collector clears only its own client.
            return {'stop_reason':'owner_stop'}
        with patch('pilot.combined_practice_feed.capture',side_effect=capture) as transport:
            feed.start();self.assertTrue(started.wait(2));feed.stop()
            transport.assert_called_once()
        self.assertEqual(account.token,'synthetic-account-token')
        self.assertFalse(feed.thread.is_alive());self.assertTrue(feed.fault)
        self.assertIs(observed['options']['observer'],feed)
        self.assertEqual(observed['client'].ROUTES,{'History/retrieveBars'})
        with self.assertRaises(ValueError):feed.start()

    def test_capture_failure_blocks_snapshot_without_restarting(self):
        feed=SharedCaptureFeed(SimpleNamespace(token='test'),{'id':POLICY.contract_id},self.root)
        with patch('pilot.combined_practice_feed.capture',side_effect=OSError('synthetic')) as transport:
            feed.start();feed.thread.join(2)
            transport.assert_called_once()
        self.assertTrue(feed.fault);self.assertEqual(feed.fault_reason,'OSError')
        with self.assertRaises(ValueError):feed.snapshot()

    def test_handoff_overflow_blocks_future_entries_without_overwrite(self):
        runner=self.runner(True)
        first={'cycle_id':'first'};second={'cycle_id':'second'}
        runner.deliver(first,self.root/'first.json');runner.deliver(second,self.root/'second.json')
        self.assertIsNotNone(runner.advisory.failure)
        self.assertEqual(runner.inbox.get_nowait()[0],first)

    def runner(self, execute=False):
        capture=self.root/'reports/orderflow/orderflow-20261013T015000Z-12345678'
        capture.mkdir(parents=True)
        feed=SimpleNamespace(capture_path=capture,connection_id='one',fault=False,
                             snapshot=lambda:Prices(100.,100.25,100.,NOW,NOW,NOW,NOW))
        journal=RunJournal(self.root/'reports/practice-runs',POLICY,'preview')
        self.addCleanup(journal.close)
        cfg=paper_config(Config(),'all','scalp')
        runner=CombinedPracticeRun(Mock(),POLICY,journal,feed,cfg,POLICY.specs[0],
            account_path([],150000.,NOW),150000.,root=self.root,adapter=Mock(),execute=execute,clock=lambda:NOW)
        return runner

    def deliver(self, runner, status='candidate', connection='one'):
        cid='b'*32; folder=runner.combined.run/cid; folder.mkdir()
        team=self.root/'reports/research-team/team-20261013T020000Z-12345678';team.mkdir(parents=True)
        source={'run_id':runner.feed.capture_path.name,'contract_id':POLICY.contract_id,
                'connection_id':connection,'complete_read':True}
        runner.advisory.latest={'status':'live','as_of':NOW.isoformat(),
            'source':{**source,'integrity':'prefix_only','last_at':NOW.isoformat()},
            'coverage':{'contiguous':True},'liquidity':{'status':'ready'}}
        packet={'contract_id':POLICY.contract_id,'expires_at':(NOW+timedelta(seconds=180)).isoformat(),
            'source_hashes':{},'market':{'source':source,'as_of':NOW.isoformat(),
            'coverage':{'contiguous':True},'depth_status':'ready','features':{
                'observed_atr_14':{'status':'ready','value':4.},
                'delta_ratio_60s':{'status':'ready','value':.3},
                'observed_n_level_imbalance':{'status':'ready','value':.3}}}}
        forecast={'status':'completed','contract_id':POLICY.contract_id,'source':source,
            'input_as_of':NOW.isoformat(),'available_at':NOW.isoformat(),
            'target_close_at':(NOW+timedelta(minutes=5)).isoformat(), 'last_close':100.,'paths':[[104.]*5]*4}
        write_json(folder/'forecast.json',forecast)
        write_json(team/'packet.json',packet)
        write_json(team/'status.json',{'status':'completed','proposal':{'stance':'bullish'}})
        decisions=[decide(packet,forecast,{'stance':'bullish'},NOW,v) for v in VARIANTS]
        if status!='candidate': decisions[-1].update(status='rejected',reason='QWEN_NO_MATCHING_DIRECTION')
        result={'source':source,'contract_id':POLICY.contract_id,'cycle_id':cid,'decisions':decisions,
                'team_run':team.name,'kronos':{'status':'completed'},
                'packet_sha256':sha256_file(team/'packet.json'),'team_status_sha256':sha256_file(team/'status.json')}
        write_json(folder/'decisions.json',result)
        runner.deliver(result,folder/'decisions.json')
        return result,folder

    def test_typed_handoff_calls_existing_dispatch_only_after_checks(self):
        runner=self.runner(True);self.deliver(runner)
        with patch('pilot.combined_practice_run.session_check'), patch.object(runner,'dispatch') as dispatch:
            runner.poll_decisions(NOW)
        self.assertEqual(dispatch.call_count,1)
        signal,plan=dispatch.call_args.args
        self.assertEqual(signal.setup_context['variant_id'],CANDIDATE_ID)
        self.assertEqual(plan['quantity'],10);self.assertLessEqual(plan['risk'],250.)

    def test_preview_never_dispatches(self):
        runner=self.runner(False);self.deliver(runner)
        with patch('pilot.combined_practice_run.session_check'), patch.object(runner,'dispatch') as dispatch:
            runner.poll_decisions(NOW)
        dispatch.assert_not_called()
        self.assertTrue(any(e['event']=='preview_candidate' for e in runner.events))

    def test_opinion_rejection_not_promoted(self):
        runner=self.runner(True);self.deliver(runner,'rejected')
        with patch.object(runner,'dispatch') as dispatch:runner.poll_decisions(NOW)
        dispatch.assert_not_called()

    def test_other_connection_cannot_trade(self):
        runner=self.runner(True);self.deliver(runner,connection='other')
        with patch.object(runner,'dispatch') as dispatch:runner.poll_decisions(NOW)
        dispatch.assert_not_called()
        self.assertIn('owned market connection',runner.candidate_state[CANDIDATE_ID]['last_reason'])

    def test_signal_suppressed_by_owner_never_queued(self):
        runner=self.runner(True);self.deliver(runner);runner.active={'owned':True}
        with patch.object(runner,'dispatch') as dispatch:
            runner.poll_decisions(NOW);runner.active=None;runner.poll_decisions(NOW)
        dispatch.assert_not_called();self.assertTrue(runner.inbox.empty())

    def test_changed_packet_blocked_before_dispatch(self):
        runner=self.runner(True);result,folder=self.deliver(runner)
        (self.root/'reports/research-team'/result['team_run']/'packet.json').write_text('{}')
        with patch('pilot.combined_practice_run.session_check'), patch.object(runner,'dispatch') as dispatch:
            runner.poll_decisions(NOW)
        dispatch.assert_not_called()

    def test_stale_decision_not_refreshed_on_receipt(self):
        runner=self.runner(True);self.deliver(runner)
        with patch.object(runner,'dispatch') as dispatch:runner.poll_decisions(NOW+timedelta(seconds=3))
        dispatch.assert_not_called()

    def assert_current_fault_blocks(self,field,value):
        runner=self.runner(True);self.deliver(runner)
        runner.advisory.latest[field]=value
        with patch('pilot.combined_practice_run.session_check'),patch.object(runner,'dispatch') as dispatch:
            runner.poll_decisions(NOW)
        dispatch.assert_not_called()
        self.assertIn('no longer ready',runner.candidate_state[CANDIDATE_ID]['last_reason'])

    def test_new_gap_invalidates_frozen_healthy_candidate(self):
        self.assert_current_fault_blocks('coverage',{'contiguous':False})

    def test_new_depth_fault_invalidates_frozen_healthy_candidate(self):
        self.assert_current_fault_blocks('liquidity',{'status':'invalid'})

    def test_required_depth_recovery_invalidates_frozen_healthy_candidate(self):
        self.assert_current_fault_blocks('liquidity',{'status':'ready','recovery':{'required':True}})


if __name__=='__main__':unittest.main()

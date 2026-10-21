import copy
from datetime import timedelta
import json
import os
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace

from pilot.combined_native import simulate
from pilot.combined_live_sim import LiveSimulation
from pilot.combined_policy import VARIANTS, METHOD
from pilot.learned_data import write_json
from test_combined_shadow import NOW, CONTRACT, candidate


def quotes(prices):
    return [{'available_at':(NOW+timedelta(seconds=i)).isoformat(),'bid':p,'ask':p+.25}
            for i,p in enumerate(prices)]


@unittest.skipUnless(os.environ.get('MNQ_NAUTILUS_SMOKE')=='1','Explicit optional native runtime only')
class StreamingNativeTests(unittest.TestCase):
    def test_restart_cannot_extend_prior_entry_window(self):
        prior = (NOW-timedelta(hours=2)).isoformat()
        result = simulate(CONTRACT,quotes([100]*4+[116]*5),[candidate()],'kronos',risk_window_start=prior)
        self.assertEqual(result['attempts'],0)
        self.assertEqual(result['risk_window_start'],prior)
        with self.assertRaises(ValueError):
            simulate(CONTRACT,quotes([100]),[candidate()],'kronos',risk_window_start=(NOW+timedelta(seconds=1)).isoformat())

    def test_receipt_observer_delivery_and_exit_end_to_end(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);run=root/'combined-test';run.mkdir()
            live=LiveSimulation(root,run)
            engine=SimpleNamespace(contract_id=CONTRACT,connection_id='one')
            def feed(rows):
                for q in rows:
                    at=q['available_at']
                    live.capture(engine,{'kind':'quote',**q,'contract_id':CONTRACT,
                        'connection_id':'one','timestamp':at,'received_at':at,'processed_at':at,
                        **{k:at for k in ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at')}},
                        {'run_id':'capture','receipt_sha256':'a'*64,'prefix_bytes':1})
            feed(quotes([100]))
            self.assertEqual(live.source,('capture',CONTRACT,'one'))
            doc={'method':METHOD,'orders_enabled':False,'cycle_id':'a'*32,
                'contract_id':CONTRACT,'source':{'run_id':'capture','connection_id':'one'},
                'decisions':[candidate()]}
            path=run/'decisions.json';write_json(path,doc);live.deliver(doc,path)
            live.advance({},NOW)
            self.assertEqual(len(live.streams),3)
            feed(quotes([100]*4+[116]*5)[1:])
            live.advance({},NOW+timedelta(seconds=9))
            k=live.last_document['results'][0]
            self.assertEqual(len(k['fills']),2);self.assertFalse(k['censored'])
            self.assertAlmostEqual(k['net_usd'],287.8)
            live.finish()
            self.assertFalse(live.last_document['practice_activation_allowed'])

    def test_batches_preserve_position_and_match_offline_exit(self):
        rows=quotes([100]*4+[116]*5)
        expected=simulate(CONTRACT,rows,[candidate()],'kronos')
        stream=simulate(CONTRACT,rows[:2],[candidate()],'kronos',streaming=True)
        try:
            self.assertEqual(stream.snapshot()['open_quantity'],10)
            self.assertIsNotNone(stream.snapshot()['marked_trade_net_usd'])
            for batch in (rows[2:4],rows[4:6],rows[6:]): stream.push(batch)
            actual=stream.snapshot()
            for key in ('net_usd','attempts','losses','open_orders','open_positions','censored'):
                self.assertEqual(actual[key],expected[key],key)
            self.assertEqual([(x['at_ns'],x['price']) for x in actual['fills']],
                             [(x['at_ns'],x['price']) for x in expected['fills']])
        finally: stream.close()

    def test_follow_later_decision_and_do_not_reset_account(self):
        rows=quotes([100]*4+[116]*3+[100]*4+[116]*4)
        stream=simulate(CONTRACT,rows[:7],[candidate()],'kronos',streaming=True)
        try:
            stream.add_decisions([candidate(NOW+timedelta(seconds=7))])
            stream.push(rows[7:])
            result=stream.snapshot()
            self.assertEqual(result['attempts'],2)
            self.assertEqual(len(result['fills']),4)
            self.assertAlmostEqual(result['net_usd'],575.6)
            stream.add_decisions([candidate()])
            self.assertEqual(stream.snapshot()['events'][-1]['reason'],'DECISION_DELIVERED_AFTER_SIM_CLOCK')
        finally: stream.close()

    def test_equal_time_across_batches_cannot_fill_entry(self):
        row=quotes([100])
        stream=simulate(CONTRACT,row,[candidate()],'kronos',streaming=True)
        try:
            stream.push(copy.deepcopy(row))
            self.assertEqual(stream.snapshot()['fills'],[])
            stream.push(quotes([100,100])[1:])
            self.assertEqual(len(stream.snapshot()['fills']),1)
            with self.assertRaises(ValueError): stream.push(row)
        finally: stream.close()

    def test_max_hold_still_exits_after_many_batches(self):
        rows=quotes([100]*605)
        stream=simulate(CONTRACT,rows[:2],[candidate()],'kronos',streaming=True)
        try:
            for start in range(2,len(rows),31): stream.push(rows[start:start+31])
            result=stream.snapshot()
            self.assertEqual(len(result['fills']),2)
            self.assertFalse(result['censored'])
            self.assertEqual(result['open_positions'],0)
        finally: stream.close()


class LiveSimulationTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.run=self.root/'combined-test';self.run.mkdir()
        self.live=LiveSimulation(self.root,self.run)
        self.live.source=('capture',CONTRACT,'one');self.live.contract=CONTRACT

    def test_no_candidates_no_native_engines_and_no_broker_authority(self):
        self.live.advance({},NOW)
        state=json.loads(self.live.status_path.read_text())
        self.assertEqual(state['status'],'waiting_for_candidate')
        self.assertFalse(state['orders_enabled']);self.assertFalse(state['practice_activation_allowed'])
        self.live.finish();self.assertEqual(len(list(self.run.glob('live-final-*'))),1)

    def test_new_observation_boundary_excludes_old_quotes_but_keeps_freshness_guard(self):
        from types import SimpleNamespace
        live=LiveSimulation(self.root,self.run,observe_from=NOW.isoformat())
        engine=SimpleNamespace(contract_id=CONTRACT,connection_id='one')
        source={'run_id':'capture'}
        def quote(at, side_age=0):
            return {'kind':'quote','bid':100,'ask':100.25,'timestamp':at.isoformat(),
                'received_at':at.isoformat(),'processed_at':at.isoformat(),
                **{key:(at-timedelta(seconds=side_age)).isoformat() for key in
                   ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at')}}
        live.capture(engine,quote(NOW-timedelta(seconds=10),3),source)
        self.assertIsNone(live.failure);self.assertIsNone(live.source);self.assertEqual(live.quotes,[])
        live.capture(engine,quote(NOW),source)
        self.assertEqual(len(live.quotes),1)
        live.capture(engine,quote(NOW+timedelta(seconds=1),3),source)
        self.assertEqual(live.failure,'QUOTE_SIDE_TIMING_INVALID')

    def test_changed_delivered_evidence_stops_without_execution(self):
        path=self.run/'decision.json';result={'status':'fixture'};write_json(path,result)
        self.live.deliver(result,path);path.write_text('{}')
        self.live.advance({},NOW)
        self.assertTrue(self.live.finished);self.assertFalse(self.live.streams)

    def test_quote_fault_retains_precise_safe_diagnostics_without_forwarding(self):
        engine=SimpleNamespace(contract_id=CONTRACT,connection_id='one')
        row={'kind':'quote','bid':100,'ask':100.25,'timestamp':NOW.isoformat(),
            'received_at':NOW.isoformat(),'processed_at':NOW.isoformat(),
            'bid_timestamp':NOW.isoformat(), 'bid_received_at':NOW.isoformat(),
            'ask_timestamp':(NOW-timedelta(seconds=2.192641)).isoformat(),
            'ask_received_at':(NOW-timedelta(seconds=2.192641)).isoformat(),
            'secret':'must not be copied'}
        self.live.capture(engine,row,{'run_id':'capture'})
        self.assertEqual(self.live.quotes,[])
        self.live.advance({},NOW)
        fault=self.live.last_document['quote_timing_fault']
        self.assertEqual(fault['side_age_seconds']['ask_timestamp'],2.192641)
        self.assertEqual(fault['invalid_sides'],{'ask_timestamp':'stale','ask_received_at':'stale'})
        self.assertFalse(fault['quote_forwarded_to_simulator'])
        self.assertNotIn('must not be copied',self.live.status_path.read_text())
        final=json.loads(next(self.run.glob('live-final-*')).read_text())
        self.assertEqual(final['quote_timing_fault'],fault)

    def test_quote_fault_classifies_missing_side_times(self):
        engine=SimpleNamespace(contract_id=CONTRACT,connection_id='one')
        row={'kind':'quote','timestamp':NOW.isoformat(),'received_at':NOW.isoformat(),
            'processed_at':NOW.isoformat(),
            'ask_timestamp':NOW.isoformat(),
            'ask_received_at':NOW.isoformat()}
        self.live.capture(engine,row,{'run_id':'capture'})
        self.assertEqual(self.live.quote_timing_fault['invalid_sides'],
            {'bid_timestamp':'missing','bid_received_at':'missing'})
        self.assertEqual(self.live.failure,'QUOTE_SIDE_TIMING_INVALID')

    def test_malformed_availability_still_rejects_before_any_quote_is_forwarded(self):
        row={'kind':'quote','timestamp':'bad','received_at':NOW.isoformat()}
        with self.assertRaises(ValueError):
            self.live.capture(SimpleNamespace(contract_id=CONTRACT,connection_id='one'),row,{'run_id':'capture'})
        self.assertEqual(self.live.quotes,[])

    def test_quote_at_exact_side_age_limit_still_accepted(self):
        engine=SimpleNamespace(contract_id=CONTRACT,connection_id='one')
        row={'kind':'quote','bid':100,'ask':100.25,'timestamp':NOW.isoformat(),
             'received_at':NOW.isoformat(),'processed_at':NOW.isoformat(),
             **{k:(NOW-timedelta(seconds=2)).isoformat() for k in
                ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at')}}
        self.live.capture(engine,row,{'run_id':'capture'})
        self.assertIsNone(self.live.failure);self.assertIsNone(self.live.quote_timing_fault)
        self.assertEqual(len(self.live.quotes),1)

    def test_source_switch_cannot_reset_simulation(self):
        with self.assertRaises(ValueError):self.live.reset()
        self.live.advance({'status':'invalid'},NOW)
        self.assertTrue(self.live.finished)
        self.assertEqual(self.live.last_document['reason'],'SOURCE_INTEGRITY_INVALID')

    def test_finalization_retains_waiting_status_and_blocks_further_work(self):
        self.live.advance({'source':{'integrity':'finalized_bytes_verified'}},NOW)
        self.assertTrue(self.live.finished)
        self.assertEqual(self.live.last_document['reason'],'CAPTURE_FINALIZED')


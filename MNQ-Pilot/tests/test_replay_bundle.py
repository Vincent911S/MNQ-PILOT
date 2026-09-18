"""Synthetic live-app capture compared with credential-free bundle replay."""
import csv
from contextlib import redirect_stdout
from copy import deepcopy
from datetime import timedelta
import io
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import Mock, patch

from pilot.cli import main
from pilot.coverage_calendar import CoverageCalendar, default_calendar
from pilot.domain import Print, stamp, tick_round
from pilot.market import Bar
from pilot.market_data import TradeEvent
from pilot.feeds import read_events
from pilot.journal import Journal
from contextlib import closing
from pilot.replay_bundle import BundleCapture, canonical, digest, replay_bundle
from pilot.server import App, ROOT
from test_scalps import FIXTURES

START = stamp('2026-09-15T00:00:00Z')


class BundleTests(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        shutil.copy(ROOT/'config.json',self.root/'config.json')
        self.app=App(self.root);self.app.paper_session='all';self.app.paper_strategy='scalp'
        self.app.adaptive_enabled=False;self.app.change_source('shadow')
        self.app.contract={'id':'MNQ-fixture','name':'Synthetic MNQ'};self.app.client=object()
        self.app.replay_capture=BundleCapture(self.app.engine,'MNQ-fixture')
        self.clock=self.enterContext(patch('pilot.server.datetime'))
        self.clock.now.return_value=START
        self.addCleanup(self.close)

    def close(self):
        self.app.stop()
        if self.app.history_thread:self.app.history_thread.join(3)
        self.app.close()

    def epoch(self):
        with patch.object(self.app,'begin_history'):self.app.transport_epoch(self.app.client,self.app.contract)

    def deliver(self,t,price=23000,volume=10):
        self.clock.now.return_value=t
        a=self.app;a.receipt_sequence+=1
        a.receive_event(TradeEvent(a.contract['id'],a.connection_id,a.receipt_sequence,t,t,price,volume,0))

    def arm(self):
        with patch.object(self.app,'thread',Mock(is_alive=Mock(return_value=True))):
            self.app.action('/api/arm',{})

    def finish(self):
        self.app.stop()
        return self.app.replay_document()

    def simple(self):
        self.epoch();self.deliver(START);return self.finish()

    def test_real_signals_fills_and_rejections_match_golden(self):
        frozen=json.loads((Path(__file__).parent/'fixtures'/'replay-golden-calendar.json').read_text())
        with patch('pilot.replay_bundle.default_calendar',return_value=CoverageCalendar(frozen)):
            self.app.replay_capture=BundleCapture(self.app.engine,'MNQ-fixture')
        self.epoch();self.deliver(START-timedelta(seconds=1))
        for i,(o,h,l,c,v) in enumerate(FIXTURES['pullback']+[(111,125,110.75,122,100)]*4):
            knots=[o,h,l,c]
            for second in range(60):
                if i==13 and second==0:self.arm()
                index=min(second//20,2);part=min((second-index*20)/19,1)
                price=tick_round(23000+knots[index]+(knots[index+1]-knots[index])*part)
                self.deliver(START+timedelta(minutes=i,seconds=second),price)
        if self.app.engine.position:
            self.app.action('/api/flatten',{})
        document=self.finish();result=replay_bundle(document)
        self.assertTrue(result['parity'])
        outcomes=result['outcome']
        self.assertGreater(len(outcomes['trades']),0)
        self.assertTrue(any(d['status']=='filled' for d in outcomes['decisions']))
        self.assertTrue(any(d['status']=='blocked' for d in outcomes['decisions']))
        fixture=json.loads((Path(__file__).parent/'fixtures'/'replay-golden.json').read_text())
        actual={'trades':len(outcomes['trades']),'decisions':len(outcomes['decisions']),
                'net':round(sum(t['net'] for t in outcomes['trades']),2),
                'outcome_sha256':digest(outcomes)}
        self.assertEqual(actual,fixture)
        self.assertEqual(replay_bundle(document)['outcome'],outcomes)
        current=default_calendar();updated=deepcopy(document)
        updated['payload']['header']['calendar']=current.spec
        updated['payload']['expected']['readiness']['calendar_version']=current.version
        updated['payload']['expected']['readiness']['calendar_sha256']=current.digest
        updated['sha256']=digest(updated['payload'])
        current_outcome=replay_bundle(updated)['outcome']
        self.assertEqual({k:v for k,v in current_outcome.items() if k!='readiness'},
                         {k:v for k,v in updated['payload']['expected'].items() if k!='readiness'})
        expected_readiness=updated['payload']['expected']['readiness']
        for name in ('previous_week_poc','previous_week_vah','previous_week_val'):
            feature=expected_readiness['features'][name]
            self.assertEqual((feature['required_minutes'],feature['missing_minutes'],feature['reasons']),
                             (4095,4095,['HOLIDAY_SCHEDULE_UNVERIFIED:2026-09-07',
                                         'HOLIDAY_SCHEDULE_UNVERIFIED:2026-09-08']))
            feature['required_minutes']=5235;feature['missing_minutes']=5235
            feature['reasons']=['HOLIDAY_SCHEDULE_UNVERIFIED:2026-09-08']
        self.assertEqual(json.loads(canonical(current_outcome['readiness'])),expected_readiness)
        updated['sha256']=digest(updated['payload'])
        self.assertTrue(replay_bundle(updated)['parity'])

    def test_same_epoch_gap_is_replayed_without_inventing_a_socket_change(self):
        self.epoch();self.deliver(START)
        self.app.pause_data('Synthetic same-socket gap')
        with patch.object(self.app,'begin_history'):
            self.deliver(START+timedelta(seconds=1),23001)
        result=replay_bundle(self.finish())
        self.assertTrue(result['parity']);self.assertEqual(result['epochs'],1)
        self.assertTrue(result['outcome']['data_paused'])

    def test_reconnect_and_rejected_stale_receipt_preserve_watermarks(self):
        self.epoch();self.deliver(START)
        self.app.transport_disconnected('Synthetic disconnect');self.epoch()
        self.clock.now.return_value=START+timedelta(seconds=40)
        a=self.app;a.receipt_sequence+=1
        a.receive_event(TradeEvent(a.contract['id'],a.connection_id,a.receipt_sequence,
                                   self.clock.now.return_value,START,23000,1))
        with patch.object(a,'begin_history'):self.deliver(START+timedelta(seconds=41),23001)
        result=replay_bundle(self.finish())
        self.assertTrue(result['parity']);self.assertEqual(result['epochs'],2)
        self.assertEqual(result['applied_prints'],2)

    def test_history_context_is_embedded_and_replayed_across_a_seam(self):
        a=self.app;seam=START+timedelta(minutes=1);cutoff=START
        self.clock.now.return_value=cutoff+timedelta(seconds=10)
        def download(client,contract,start,end,path,cancel,progress):
            if end<=cutoff:
                self.deliver(cutoff+timedelta(seconds=10),23002)
                rows=[Bar((cutoff-timedelta(minutes=i)).isoformat(),23000,23002,22999,23001,100) for i in range(20,0,-1)]
            else:
                self.deliver(seam+timedelta(seconds=1),23010)
                rows=[Bar(cutoff.isoformat(),23000,23002,22999,23001,100)]
            with path.open('w',newline='') as f:
                w=csv.writer(f);w.writerow(['timestamp','open','high','low','close','volume'])
                for b in rows:w.writerow([b.timestamp,b.open,b.high,b.low,b.close,b.volume])
        with patch('pilot.server.HistoryCancellation.wait',return_value=False),patch('pilot.historical.download_bars',side_effect=download):
            a.transport_epoch(a.client,a.contract);a.history_thread.join(3)
            self.assertFalse(a.history_thread.is_alive())
        self.assertTrue(a.engine.market.history_seeded)
        document=self.finish();result=replay_bundle(document)
        self.assertTrue(result['parity']);self.assertEqual(result['applied_prints'],1)
        self.assertIn('approximate',result['outcome']['market']['vwap_basis'])
        applied=next(r for r in document['payload']['records'] if r['kind']=='print')
        receipt=next(r for r in document['payload']['records'] if r['kind']=='receipt')['payload']['event']
        applied['payload']['receipt']=f"{receipt['connection_id']}:{receipt['sequence']}"
        document['sha256']=digest(document['payload'])
        with self.assertRaisesRegex(ValueError,'overlaps'):replay_bundle(document)

    def test_history_failure_records_live_fallback(self):
        a=self.app
        def fail(*args):
            self.deliver(START,23000);raise ValueError('fixture history failure')
        with patch('pilot.historical.download_bars',side_effect=fail):
            a.transport_epoch(a.client,a.contract);a.history_thread.join(3)
            self.assertFalse(a.history_thread.is_alive())
        self.assertFalse(a.engine.market.history_seeded)
        self.assertTrue(replay_bundle(self.finish())['parity'])

    def test_corruption_unknown_version_and_code_drift_are_rejected(self):
        document=self.simple()
        changed=deepcopy(document);changed['payload']['header']['version']=2
        with self.assertRaisesRegex(ValueError,'checksum'):replay_bundle(changed)
        changed['sha256']=digest(changed['payload'])
        with self.assertRaisesRegex(ValueError,'version'):replay_bundle(changed)
        changed=deepcopy(document);changed['payload']['header']['code_sha256']='0'*64
        changed['sha256']=digest(changed['payload'])
        with self.assertRaisesRegex(ValueError,'code differs'):replay_bundle(changed)

    def test_missing_mixed_duplicate_and_obsolete_receipts_are_rejected(self):
        document=self.simple()
        for change in ('missing','mixed','sequence','duplicate'):
            value=deepcopy(document);records=value['payload']['records']
            receipt=next(r for r in records if r['kind']=='receipt')
            applied=next(r for r in records if r['kind']=='print')
            if change=='missing':applied['payload']['receipt']='absent:1'
            if change=='mixed':receipt['payload']['event']['contract_id']='other'
            if change=='sequence':receipt['payload']['event']['sequence']=2
            if change=='duplicate':
                records.insert(records.index(applied)+1,deepcopy(applied))
                for i,r in enumerate(records,1):r['ordinal']=i
            value['sha256']=digest(value['payload'])
            with self.subTest(change=change),self.assertRaises(ValueError):replay_bundle(value)

    def test_truncated_or_reordered_lifecycle_is_rejected(self):
        value=self.simple();records=value['payload']['records']
        records[:]=[r for r in records if r['kind']!='stop']
        value['sha256']=digest(value['payload'])
        with self.assertRaises(ValueError):replay_bundle(value)

    def test_capture_limit_invalidates_export_without_affecting_print_processing(self):
        self.epoch()
        with patch('pilot.replay_bundle.MAX_RECORDS',1):self.deliver(START,23001)
        self.assertEqual(self.app.engine.market.last.price,23001)
        self.assertIsNotNone(self.app.replay_capture.error)
        with self.assertRaisesRegex(ValueError,'limit'):self.finish()

    def test_capture_is_frozen_after_stop_and_does_not_auto_flatten(self):
        document=self.simple();self.app.action('/api/pause',{})
        self.assertEqual(document,self.app.replay_document())
        self.assertTrue(replay_bundle(document)['parity'])

    def test_unidentified_print_invalidates_capture(self):
        self.epoch();self.app.receive(Print(START,23000,1));self.app.stop()
        with self.assertRaisesRegex(ValueError,'identity'):self.app.replay_document()

    def test_cli_bundle_replay_is_offline_and_does_not_overwrite_output(self):
        path=self.root/'input.mnq-replay.json';path.write_bytes(canonical(self.simple()))
        report=self.root/'report.json'
        args=['pilot','replay-bundle',str(path),'--output',str(report)]
        with patch('sys.argv',args),patch('pilot.cli.ProjectX') as broker,redirect_stdout(io.StringIO()):
            main();broker.assert_not_called()
            with self.assertRaises(FileExistsError):main()
        self.assertTrue(json.loads(report.read_text())['parity'])

    def test_calendar_is_embedded_and_outcome_mismatch_is_reported(self):
        value=self.simple()
        self.assertEqual(value['payload']['header']['calendar']['evidence_policy'],
                         {'schema_version':1,'required':True})
        with patch('pilot.replay_bundle.default_calendar',side_effect=AssertionError('Do not load current calendar')):
            self.assertTrue(replay_bundle(value)['parity'])
        value['payload']['expected']['account']['balance']+=1
        value['sha256']=digest(value['payload'])
        self.assertFalse(replay_bundle(value)['parity'])

    def test_capture_rejects_existing_position_and_unstopped_export(self):
        self.app.engine.position={'remaining':1}
        with self.assertRaisesRegex(ValueError,'fresh'):BundleCapture(self.app.engine,'MNQ')
        self.app.engine.position=None
        with self.assertRaisesRegex(ValueError,'Stop'):self.app.replay_capture.export()

    def test_unknown_operation_and_missing_record_are_rejected(self):
        for change in ('kind','ordinal'):
            value=deepcopy(self.simple())
            value['payload']['records'][0][change]='execute' if change=='kind' else 2
            value['sha256']=digest(value['payload'])
            with self.assertRaises(ValueError):replay_bundle(value)

    def test_invalid_history_and_future_context_are_rejected(self):
        value=self.simple()
        for change in ('future','price','flow'):
            doc=deepcopy(value)
            bar={'timestamp':(START-timedelta(minutes=1)).isoformat(),'open':23000,'high':23001,'low':22999,'close':23000,'volume':100}
            epoch=doc['payload']['records'][0]['payload']['evidence']['connection_id']
            seed={'ordinal':2,'kind':'history','payload':{'seam':START.isoformat(),'applied_at':START.isoformat(),'rows':[bar],
                                                       'contract_id':'MNQ-fixture','connection_id':epoch}}
            if change=='future':seed['payload']['applied_at']=(START-timedelta(seconds=1)).isoformat()
            if change=='price':bar['high']=1
            if change=='flow':bar['classified']=100
            records=doc['payload']['records'];records.insert(1,seed)
            for i,r in enumerate(records,1):r['ordinal']=i
            doc['sha256']=digest(doc['payload'])
            with self.subTest(change=change),self.assertRaises(ValueError):replay_bundle(doc)

    def test_cli_export_preserves_identities_and_replay_observes_short_epoch_gap(self):
        database=self.root/'export.sqlite';target=self.root/'ticks.csv';replayed=self.root/'replayed.sqlite'
        with closing(Journal(database)) as journal:
            for i,epoch in enumerate(('one','two')):
                t=START+timedelta(seconds=i)
                event=TradeEvent('MNQ',epoch,1,t,t,23000,1)
                journal.record_print(event.to_print(),event)
        output=io.StringIO()
        with patch('sys.argv',['pilot','export-ticks','--database',str(database),'--output',str(target)]),redirect_stdout(output):main()
        self.assertEqual([e.connection_id for e in read_events(target)],['one','two'])
        with patch('sys.argv',['pilot','replay',str(target),'--database',str(replayed),'--session','all','--strategy','scalp']),redirect_stdout(io.StringIO()) as result:
            main()
        self.assertEqual(json.loads(result.getvalue())['gap_resets'],1)
        # Windows will expose leaked SQLite handles when the temporary tree is removed.

    def test_cli_export_rejects_mixed_contracts_without_creating_an_output(self):
        database=self.root/'mixed.sqlite';target=self.root/'ticks.csv'
        with closing(Journal(database)) as journal:
            for contract in ('MNQ-A','MNQ-B'):
                event=TradeEvent(contract,contract,1,START,START,23000,1)
                journal.record_print(event.to_print(),event)
        with patch('sys.argv',['pilot','export-ticks','--database',str(database),'--output',str(target)]):
            with self.assertRaisesRegex(SystemExit,'Multiple'):main()
        self.assertFalse(target.exists())

    def test_opt_in_connect_uses_fresh_capture_and_exports_after_stop(self):
        a=self.app;a.capture_requested=True
        def stream(client,contract,receive,status,fault,on_disconnect,on_epoch):
            value=Mock()
            def run():
                on_epoch();receive(Print(START,23000,10));a.stop()
            value.run.side_effect=run
            return value
        with patch('pilot.server.ProjectX') as client,patch('pilot.server.TradeStream',side_effect=stream),patch.object(a,'begin_history'):
            client.return_value.select_mnq.return_value={'id':'MNQ-fixture','name':'Synthetic MNQ'}
            a.connect();a.thread.join(3);self.assertFalse(a.thread.is_alive())
        result=replay_bundle(a.replay_document())
        self.assertTrue(result['parity']);self.assertEqual(result['applied_prints'],1)

    def test_open_position_reconnect_keeps_management_and_does_not_reseed(self):
        self.epoch();self.deliver(START-timedelta(seconds=1));self.arm()
        for i,(o,h,l,c,v) in enumerate(FIXTURES['pullback']+[(111,125,110.75,122,100)]*4):
            knots=[o,h,l,c]
            for second in range(60):
                index=min(second//20,2);part=min((second-index*20)/19,1)
                price=tick_round(23000+knots[index]+(knots[index+1]-knots[index])*part)
                t=START+timedelta(minutes=i,seconds=second)
                self.deliver(t,price)
                if self.app.engine.position:
                    self.app.transport_disconnected('Synthetic open-position reconnect')
                    self.app.transport_epoch(self.app.client,self.app.contract)
                    self.assertIsNone(self.app.history_thread)
                    self.deliver(t+timedelta(seconds=1),price)
                    self.assertTrue(self.app.engine.position['data_gap'])
                    result=replay_bundle(self.finish())
                    self.assertTrue(result['parity']);self.assertIsNotNone(result['outcome']['position'])
                    return
        self.fail('Synthetic fixture did not open its expected position')

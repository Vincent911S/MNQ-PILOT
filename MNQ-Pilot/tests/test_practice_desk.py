from dataclasses import asdict
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from pilot.practice_desk import practice_document, make_handler, recorded_history
from pilot.practice_policy import PracticePolicy
from pilot.practice_records import RunJournal, checkpoint, digest, write_once

NOW=datetime(2026,10,5,2,tzinfo=timezone.utc)
POLICY=PracticePolicy(123,'PRAC-V2-123-456','CON.F.US.MNQ.Z26')


class DeskTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.reports=self.root/'reports'/'practice-runs'

    def new_run(self,stamp=NOW):
        j=RunJournal(self.reports,POLICY,'preview',clock=lambda:NOW)
        self.addCleanup(j.close)
        plan={'policy':asdict(POLICY),'mode':'preview','created_at':NOW.isoformat()}
        write_once(j.path/'plan.json',plan);j.append('plan',digest=digest(plan))
        checkpoint(j.path/'status.json',{'schema_version':1,'status':'preview','snapshot_at':stamp.isoformat(),
                   'run_id':j.path.name,'orders_enabled':False,'metrics':{'closed_net':0.},
                   'account':{'id':123},'private_extra':'never exposed'})
        return j

    def test_empty_desk_has_unknown_metrics_and_does_not_create_runtime(self):
        d=practice_document(self.reports,now=NOW)
        self.assertEqual(d['status'],'not_started');self.assertEqual(d['metrics'],{})
        self.assertFalse(self.reports.exists());self.assertIsNone(d['account'])

    def test_stale_snapshot_cannot_claim_live_permission(self):
        self.new_run(NOW-timedelta(seconds=11))
        d=practice_document(self.reports,now=NOW)
        self.assertEqual(d['status'],'stale');self.assertFalse(d['orders_enabled'])
        self.assertNotIn('private_extra',d)

    def test_archive_selection_and_path_traversal(self):
        j=self.new_run()
        d=practice_document(self.reports,j.path.name,now=NOW)
        self.assertEqual(d['run_id'],j.path.name)
        for value in ('../secret','C:/Windows','practice-run-missing'):
            with self.assertRaises(ValueError):practice_document(self.reports,value,now=NOW)

    def test_final_flat_is_historical_not_fresh_current_exposure(self):
        j=self.new_run()
        j.finish({'status':'stopped','snapshot_at':NOW.isoformat(),'reconciled_flat':True,
                  'account_read_at':NOW.isoformat(),'orders_enabled':True})
        d=practice_document(self.reports,now=NOW+timedelta(days=1))
        self.assertTrue(d['is_final']);self.assertTrue(d['reconciled_flat'])
        self.assertFalse(d['account_snapshot_fresh']);self.assertFalse(d['orders_enabled'])

    def test_http_blocks_mutations_and_foreign_hosts(self):
        self.new_run()
        server=ThreadingHTTPServer(('127.0.0.1',0),make_handler(self.root))
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        try:
            base=f'http://127.0.0.1:{server.server_port}'
            with urlopen(base+'/api/practice-desk') as r:self.assertEqual(json.load(r)['schema_version'],1)
            for req in (Request(base+'/api/execute',data=b'{}',method='POST'),
                        Request(base+'/api/practice-desk',headers={'Host':'evil.example'})):
                with self.assertRaises(HTTPError) as err:urlopen(req)
                self.assertEqual(err.exception.code,403)
        finally:
            server.shutdown();server.server_close();worker.join()


class CumulativeDeskTests(unittest.TestCase):
    def setUp(self):
        self.temp=TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)

    def record(self, name, net, *, account=123, mode='execute', manual=False):
        trade={'source':'broker','candidate_id':'candidate','opened':NOW.isoformat(),
               'closed':(NOW+timedelta(minutes=1)).isoformat(),'net':net,'fees':12.2,
               'side':1,'quantity':10,'entry':23000.,'exit':23001.}
        record={'run_id':name,'plan':{'policy':{'account_id':account}},'mode':mode,
                'status':'stopped','reconciled_flat':True,'trades':[trade],
                'events':[],'resolution_verified':False}
        if manual:
            record.update(status='review_required',resolution_verified=True,
                resolution={'status':'manual_trade_reconciled','created_at':(NOW+timedelta(minutes=2)).isoformat(),
                            'outcome':{'trade':trade}})
        return record

    def test_multiple_runs_manual_resolution_and_account_isolation(self):
        rows=[self.record('a',100),self.record('b',-25),self.record('c',572.8,manual=True),
              self.record('preview',999,mode='preview'),self.record('other',999,account=999)]
        d=recorded_history(self.root,rows,123)
        self.assertEqual(d['totals'],{'closed_net':647.8,'fees':36.6,'trades':3,'wins':2,'losses':1})
        self.assertEqual([r['net'] for r in d['equity']],[0.,100.,75.,647.8])
        self.assertEqual(d['scope'],'account');self.assertEqual(d['run_count'],3)
        self.assertEqual(d['unresolved_runs'],[])
        self.assertFalse(d['trades'][-1]['strategy_performance_eligible'])
        self.assertEqual(d['trades'][-1]['classification'],'manual_intervention')
        self.assertEqual(len(d['trades']),3)  # Original and resolution never double count.

    def test_archive_is_explicitly_scoped_and_unresolved_is_not_fabricated(self):
        a=self.record('a',100);b=self.record('b',200);b.update(status='review_required',trades=[])
        d=recorded_history(self.root,[a,b],123,selected='a')
        self.assertEqual(d['scope'],'run');self.assertEqual(d['totals']['closed_net'],100)
        d=recorded_history(self.root,[a,b],123)
        self.assertEqual(d['unresolved_runs'],['b']);self.assertEqual(d['totals']['trades'],1)
        self.assertEqual(d['totals']['closed_net'],100)

    def test_current_snapshot_closes_are_counted_once_and_duplicates_rejected(self):
        record=self.record('a',100);record['status']='running'
        (self.root/'a').mkdir()
        checkpoint(self.root/'a'/'status.json',{'trades':record['trades'],'events':[]})
        self.assertEqual(recorded_history(self.root,[record],123)['totals']['trades'],1)
        self.assertEqual(recorded_history(self.root,[record],123,current=('a',{'trades':[], 'events':[]}))['totals']['trades'],0)
        with self.assertRaisesRegex(ValueError,'Duplicate'):
            recorded_history(self.root,[record,record],123)

    def test_real_resolution_projection_preserves_original_failed_evidence(self):
        from test_practice_trade_resolution import TradeResolutionTests
        fixture=TradeResolutionTests();fixture.setUp();self.addCleanup(fixture.doCleanups)
        fixture.resolve()
        before=(fixture.j.path/'FINAL.json').read_bytes()
        doc=practice_document(fixture.root,now=NOW+timedelta(minutes=3))
        self.assertEqual(doc['metrics']['closed_net'],187.8)
        self.assertEqual(doc['metrics']['trades'],1)
        self.assertEqual(doc['trades'][0]['classification'],'manual_intervention')
        self.assertEqual(doc['runs'][0]['trades'],1)
        self.assertEqual(doc['history']['scope'],'account')
        self.assertEqual(doc['equity_basis'],'closed_trade_net')
        self.assertFalse(doc['orders_enabled']);self.assertFalse(doc['account_snapshot_fresh'])
        self.assertEqual((fixture.j.path/'FINAL.json').read_bytes(),before)
        archived=practice_document(fixture.root,fixture.j.path.name,now=NOW+timedelta(minutes=3))
        self.assertEqual(archived['history']['scope'],'run')
        self.assertEqual(archived['metrics']['closed_net'],187.8)


if __name__=='__main__':unittest.main()

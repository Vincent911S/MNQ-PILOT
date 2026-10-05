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

from pilot.practice_desk import practice_document, make_handler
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


if __name__=='__main__':unittest.main()

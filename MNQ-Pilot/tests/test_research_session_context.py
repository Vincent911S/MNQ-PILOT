from datetime import datetime, timedelta, timezone
from pathlib import Path
import json
import tempfile
import unittest
from unittest.mock import patch

from pilot.coverage_calendar import default_calendar
from pilot.domain import trading_day
from pilot.orderflow_collect import ResearchMarketClient
from pilot.projectx import ProjectXError
from pilot.research_session_context import capture_context, load_context


class SessionContextTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = datetime(2026,10,13,1,0,tzinfo=timezone.utc)
        for module in ('pilot.research_session_context.datetime', 'pilot.historical.datetime'):
            patched=patch(module); clock=patched.start(); self.addCleanup(patched.stop)
            clock.now.return_value=self.now+timedelta(seconds=5)
        self.calendar = default_calendar()
        self.start = self.calendar.session(trading_day(self.now)).intervals[0][0]

    def client(self, missing=False):
        rows=[]; at=self.start
        while at < self.now:
            if not missing or at != self.start+timedelta(minutes=3):
                rows.append({'t':at.isoformat(),'o':100,'h':101,'l':99,'c':100.5,'v':5})
            at+=timedelta(minutes=1)
        class Client:
            calls=[]
            def call(inner, route, payload):
                inner.calls.append((route,payload)); return {'bars':rows}
        return Client()

    def test_context_shared_ohlcv_validated_hashed_and_available_only_after_fetch(self):
        client=self.client()
        result=capture_context(client, {'id':'MNQ'}, self.root, now=self.now)
        self.assertEqual(result['status'],'available')
        self.assertEqual(result['missing_minutes'],0)
        self.assertEqual(len(client.calls),1)
        available=datetime.fromisoformat(result['available_at'])+timedelta(seconds=1)
        doc,hashes=load_context(self.root,'MNQ',available)
        self.assertEqual(doc['summary']['change_points'],.5)
        self.assertEqual(len(hashes),2)
        self.assertNotIn('vwap',doc['summary'])
        self.assertEqual(load_context(self.root,'OTHER',available)[0]['status'],'invalid')
        self.assertEqual(load_context(self.root,'MNQ',self.now-timedelta(minutes=1))[0]['status'],'invalid')
        with (self.root/'session-history.csv').open('a') as f:f.write('changed')
        self.assertEqual(load_context(self.root,'MNQ',available)[0]['status'],'invalid')

    def test_missing_minutes_remain_partial_and_failed_requests_preserved(self):
        result=capture_context(self.client(True), {'id':'MNQ'}, self.root,now=self.now)
        self.assertEqual(result['status'],'partial'); self.assertEqual(result['missing_minutes'],1)
        other=self.root/'failure'; other.mkdir()
        client=self.client()
        with patch.object(client,'call',side_effect=ValueError('private secret')):
            result=capture_context(client,{'id':'MNQ'},other,now=self.now)
        self.assertEqual(result['status'],'unavailable')
        self.assertNotIn('private secret',(other/'session-context.json').read_text())

    def test_history_permission_does_not_expand_to_accounts_or_orders(self):
        client=ResearchMarketClient('fixture','fixture')
        for route in ('Account/search','Order/place','Order/cancel','Position/closeContract'):
            with self.assertRaises(ProjectXError):client.call(route,{})
        self.assertIn('History/retrieveBars',client.ROUTES)


if __name__=='__main__':unittest.main()

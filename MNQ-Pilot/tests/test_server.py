import unittest,tempfile,threading,json,shutil
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import HTTPError
from http.server import ThreadingHTTPServer
from pilot.server import App,handler,ROOT

class ServerTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();root=Path(self.temp.name)
        self.addCleanup(self.temp.cleanup)
        shutil.copy(ROOT/'config.json',root/'config.json');shutil.copytree(ROOT/'dist',root/'dist')
        self.app=App(root);self.addCleanup(self.app.close)
        self.server=ThreadingHTTPServer(('127.0.0.1',0),handler(self.app))
        self.addCleanup(self.server.server_close)
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        self.addCleanup(self.thread.join)
        self.addCleanup(self.server.shutdown)
        self.url=f'http://127.0.0.1:{self.server.server_port}'
    def test_workspace_and_assets_serve(self):
        for path in ['/','/app.js','/backtest.js','/desk.js','/neuron-field.js','/interactive-chart.js','/vendor/lightweight-charts.js','/style.css']:
            with urlopen(self.url+path) as r:self.assertEqual(r.status,200);self.assertGreater(len(r.read()),100)
    def test_state_is_paper_only_and_contains_no_credentials(self):
        with urlopen(self.url+'/api/state') as r:s=json.load(r)
        self.assertEqual(s['execution'],'Local paper only — no broker orders')
        self.assertNotIn('api_key',s);self.assertFalse(s['armed'])
        readiness=s['market_data']['feature_readiness']
        self.assertFalse(readiness['controls_trading'])
        self.assertEqual(readiness['features']['order_book']['status'],'unavailable')
        self.assertIn('calendar_sha256',readiness)
    def test_post_requires_local_session_token(self):
        with self.assertRaises(HTTPError) as cm:urlopen(Request(self.url+'/api/arm',b'{}',method='POST'))
        self.assertEqual(cm.exception.code,403)
    def test_cross_origin_post_rejected(self):
        req=Request(self.url+'/api/pause',b'{}',{'X-Pilot-Token':self.app.token,'Origin':'https://example.com'},method='POST')
        with self.assertRaises(HTTPError) as cm:urlopen(req)
        self.assertEqual(cm.exception.code,403)
    def test_invalid_risk_does_not_mutate_config(self):
        req=Request(self.url+'/api/settings',json.dumps({'max_trade_risk':1000}).encode(),{'X-Pilot-Token':self.app.token},method='POST')
        with self.assertRaises(HTTPError) as cm:urlopen(req)
        self.assertEqual(cm.exception.code,400);self.assertEqual(self.app.cfg.max_trade_risk,200)
    def test_allowed_setting_persists(self):
        req=Request(self.url+'/api/settings',json.dumps({'base_trade_risk':150}).encode(),{'X-Pilot-Token':self.app.token},method='POST')
        with urlopen(req) as r:self.assertTrue(json.load(r)['ok'])
        self.assertEqual(self.app.engine.cfg.base_trade_risk,150)
    def test_backtest_state_and_invalid_report(self):
        with urlopen(self.url+'/api/backtest/state') as r:s=json.load(r)
        self.assertEqual(s['job']['status'],'idle');self.assertEqual(s['datasets'],[])
        with self.assertRaises(HTTPError) as cm:urlopen(self.url+'/api/backtest/report?id=invalid')
        self.assertEqual(cm.exception.code,400)
    def test_replay_capture_requires_explicit_local_opt_in_and_complete_capture(self):
        self.assertFalse(self.app.capture_requested)
        with self.assertRaises(HTTPError) as cm:urlopen(Request(self.url+'/api/replay-capture',b'{"enabled":true}',method='POST'))
        self.assertEqual(cm.exception.code,403)
        req=Request(self.url+'/api/replay-capture',b'{"enabled":true}',{'X-Pilot-Token':self.app.token},method='POST')
        with urlopen(req) as response:self.assertTrue(json.load(response)['ok'])
        self.assertTrue(self.app.capture_requested);self.assertIsNone(self.app.replay_capture)
        with self.assertRaises(HTTPError) as cm:urlopen(self.url+'/api/replay-bundle')
        self.assertEqual(cm.exception.code,400)

if __name__=='__main__':unittest.main()

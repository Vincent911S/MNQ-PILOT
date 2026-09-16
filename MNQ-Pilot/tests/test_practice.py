import unittest,tempfile,os
from pathlib import Path
from datetime import datetime,timezone,timedelta
from pilot.practice import PracticeSession
from pilot.projectx import ProjectXError
from pilot.domain import Config,Signal,Print,plan_trade

class FakeAPI:
    def __init__(self):
        self.acct={'id':1,'balance':50000.,'canTrade':True};self.orders=[];self.pos=[];self.history=[];self.calls=[]
    def accounts(self):return [self.acct]
    def open_orders(self,account):return self.orders.copy()
    def positions(self,account):return self.pos.copy()
    def bracket(self,account,contract,plan,tag):
        oid=len(self.history)+1;self.calls.append(('bracket',plan));self.history.append({'id':oid,'status':1});return {'orderId':oid}
    def call(self,path,payload):
        self.calls.append((path,payload))
        if path=='Trade/search':return {'trades':[]}
        if path=='Order/search':return {'orders':self.history.copy()}
        if path=='Order/cancel':self.orders=[o for o in self.orders if o['id']!=payload['orderId']];return {'success':True}
        if path=='Position/closeContract':self.pos=[];return {'success':True}
        raise AssertionError(path)
    def tighten_stop(self,account,order,price):self.calls.append(('tighten',price));order['stopPrice']=price

class PracticeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.api=FakeAPI();self.cfg=Config(base_trade_risk=200)
        self.session=PracticeSession(self.api,self.cfg,self.api.acct,{'id':'MNQ'},Path(self.temp.name)/'session.json')
        now=datetime.now(timezone.utc)
        self.plan=plan_trade(Signal('test',1,23000,22990,.8,[0]*7,[23070,23100,23130,23160],'test',now.isoformat()),self.cfg,50000,48000,0)
    def tearDown(self):self.temp.cleanup()
    def test_native_basket_quantities_match(self):
        self.session.submit(self.plan)
        legs=[x[1] for x in self.api.calls if x[0]=='bracket']
        self.assertEqual(sum(x['quantity'] for x in legs),8);self.assertEqual(legs[0]['quantity'],4)
    def test_existing_session_refuses_restart(self):
        with self.assertRaises(ProjectXError):PracticeSession(self.api,self.cfg,self.api.acct,{'id':'MNQ'},self.session.path)
    def test_empty_account_required(self):
        self.api.pos=[{'contractId':'MNQ','size':1}]
        with self.assertRaises(ProjectXError):self.session.submit(self.plan)
    def test_halt_prevents_basket(self):
        self.session.halted=True
        with self.assertRaises(ProjectXError):self.session.submit(self.plan)
    def test_cleanup_confirms_flat_before_canceling_stops(self):
        self.session.submit(self.plan)
        self.api.pos=[{'contractId':'MNQ','size':8}]
        self.api.orders=[{'id':20,'contractId':'MNQ','side':1,'type':4,'size':8}]
        self.session.cancel_and_flatten('test')
        paths=[x[0] for x in self.api.calls]
        self.assertLess(paths.index('Position/closeContract'),paths.index('Order/cancel'))
        self.assertIsNone(self.session.basket)
    def test_uncertain_cleanup_is_not_retried(self):
        self.session.cleanup_started=True
        with self.assertRaises(ProjectXError):self.session.cancel_and_flatten('test')
        self.assertFalse(any(x[0]=='Position/closeContract' for x in self.api.calls))
    def test_confirmed_native_tp1_tightens_every_remaining_stop(self):
        import time
        self.session.submit(self.plan)
        self.cfg.must_flatten=lambda dt:False
        for o in self.api.history:o.update(status=2,filledPrice=23000)
        self.api.history.append({'id':90,'status':2,'type':1,'side':1,'contractId':'MNQ','size':4,'filledPrice':23025})
        self.api.pos=[{'contractId':'MNQ','size':4,'type':1,'averagePrice':23000}]
        self.api.orders=[{'id':i,'contractId':'MNQ','side':1,'type':4,'size':1,'stopPrice':22990} for i in range(100,104)]
        self.session.market.update(Print(datetime.now(timezone.utc),23030,10,1));self.session.last_received=time.monotonic()
        self.api.acct['balance']=50194
        self.session.step()
        moves=[c for c in self.api.calls if c[0]=='tighten']
        self.assertEqual(len(moves),4);self.assertTrue(all(x[1]>23000 for x in moves))
        self.assertTrue(self.session.basket['tp1_done'])
    def test_missing_native_protection_forces_flatten(self):
        import time
        self.session.submit(self.plan);self.cfg.must_flatten=lambda dt:False
        for o in self.api.history:o.update(status=2,filledPrice=23000)
        self.api.pos=[{'contractId':'MNQ','size':8,'type':1,'averagePrice':23000}]
        self.api.orders=[]
        self.session.market.update(Print(datetime.now(timezone.utc),23001,10,1));self.session.last_received=time.monotonic()
        self.session.step()
        self.assertTrue(self.session.halted);self.assertEqual(self.api.pos,[])

if __name__=='__main__':unittest.main()

"""Collector boundary fault matrix: local sockets only, no provider credentials."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from pilot.orderflow_collect import capture, capture_failure, CaptureProtocol
from pilot.practice_smoke_feed import FeedError


def frame(value):
    return json.dumps(value)+'\x1e'


class CaptureReliabilityTests(unittest.TestCase):
    def run_capture(self, tail, *, bridge_error=False, socket_error=False, duration=False):
        timer=[0.0]
        messages=['{}\x1e']+[frame({'type':3,'invocationId':k}) for k in ('trades','quotes','depth')]
        messages+=tail
        class Socket:
            closed=False
            sent=[]
            def send(self,value): self.sent.append(value)
            def recv(self):
                if messages:
                    value=messages.pop(0)
                    if duration and not messages: timer[0]=1801.0
                    if isinstance(value,Exception): raise value
                    return value
                return ''
            def close(self):
                self.closed=True
                if socket_error: raise RuntimeError('secret cleanup')
        socket=Socket()
        client=SimpleNamespace(token='secret-token',username='secret-user',api_key='secret-key',
            select_mnq=lambda:{'id':'MNQ','name':'MNQ','tickSize':.25,'tickValue':.5})
        with tempfile.TemporaryDirectory() as folder, \
             patch('pilot.research_session_context.capture_context',return_value={'status':'unavailable'}), \
             patch('pilot.research_history_bridge.BridgeWorker') as bridge, \
             patch('pilot.orderflow_collect.time.monotonic',side_effect=lambda:timer[0]):
            if bridge_error: bridge.return_value.close.side_effect=RuntimeError('secret bridge')
            run=Path(folder)/'run'
            result=capture(client,run,seconds=1800,max_events=100,connect=lambda *a,**kw:socket)
            self.assertEqual(result,json.loads((run/'FINAL.json').read_text()))
            raw=(run/'receipts.jsonl').read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),result['receipts_sha256'])
            self.assertEqual(len(raw.splitlines()),result['receipts'])
            self.assertNotIn('secret',json.dumps(result))
            self.assertIsNone(client.token);self.assertIsNone(client.api_key)
            self.assertTrue(socket.closed)
            self.assertFalse(result['broker_orders_enabled'])
            allowed={'SubscribeContractTrades','SubscribeContractQuotes','SubscribeContractMarketDepth'}
            for sent in socket.sent:
                doc=json.loads(sent.rstrip('\x1e'))
                if 'target' in doc:self.assertIn(doc['target'],allowed)
            return result

    def test_server_close_retains_safe_code_without_provider_error(self):
        r=self.run_capture([frame({'type':7,'error':'secret provider payload','allowReconnect':True})])
        self.assertEqual(r['failure']['code'],'MARKET_CONNECTION_CLOSED')
        self.assertEqual(r['failure']['server_close'],{'error_present':True,'allow_reconnect':True})
        self.assertEqual(r['failure']['stage'],'market_protocol')
        self.assertEqual(r['stop_reason'],'capture_fault_FeedError')

    def test_primary_fault_survives_both_cleanup_failures(self):
        r=self.run_capture([''],bridge_error=True,socket_error=True)
        self.assertEqual(r['failure']['code'],'MARKET_SOCKET_CLOSED')
        self.assertEqual([x['stage'] for x in r['cleanup_failures']],['bridge_cleanup','socket_cleanup'])

    def test_parser_failure_matrix_retains_specific_reason(self):
        now=datetime.now(timezone.utc).isoformat()
        cases=[(frame({'type':3,'invocationId':'depth','error':'secret'}),'DEPTH_SUBSCRIPTION_REJECTED'),
               (frame({'type':1,'target':'GatewayTrade','arguments':['wrong',{}]}),'MARKET_CONTRACT_MISMATCH'),
               (frame({'type':1,'target':'GatewayQuote','arguments':['MNQ',{'symbol':'F.US.MNQ','bestBid':100}]}),'MISSING_EVENT_TIMESTAMP'),
               (frame({'type':1,'target':'GatewayTrade','arguments':['MNQ',{'symbolId':'F.US.MNQ','timestamp':now,'price':100,'volume':0}]}),'INVALID_TRADE_VOLUME')]
        for value,expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.run_capture([value])['failure']['code'],expected)

    def test_unknown_exception_text_never_persisted(self):
        r=self.run_capture([ValueError('secret provider payload')])
        self.assertEqual(r['failure']['code'],'UNCLASSIFIED_CAPTURE_ERROR')
        self.assertEqual(r['failure']['stage'],'socket_receive')

    def test_partial_frame_at_duration_is_not_successful(self):
        r=self.run_capture(['{"type":'],duration=True)
        self.assertEqual(r['failure']['code'],'INCOMPLETE_MARKET_FRAME_AT_DURATION_LIMIT')

    def test_complete_duration_retains_trade_and_hash(self):
        now=datetime.now(timezone.utc).isoformat()
        r=self.run_capture([frame({'type':1,'target':'GatewayTrade','arguments':['MNQ',
            {'symbolId':'F.US.MNQ','timestamp':now,'price':100,'volume':2,'type':0}]})],duration=True)
        self.assertEqual(r['stop_reason'],'duration_limit')
        self.assertEqual(r['receipts'],1)
        self.assertIsNone(r['failure']);self.assertEqual(r['cleanup_failures'],[])

    def test_future_clock_fault_retains_actual_offset_without_relaxing_bound(self):
        now=datetime.now(timezone.utc)
        protocol=CaptureProtocol('MNQ','c',lambda:now)
        with self.assertRaises(FeedError) as caught:protocol._available(now+timedelta(seconds=2))
        detail=capture_failure(caught.exception,'market_protocol',protocol)
        self.assertEqual(detail['code'],'MARKET_EVENT_EXCEEDS_FUTURE_TIME_BOUND')
        self.assertEqual(detail['availability']['lead_seconds'],2)

    def test_unknown_feederror_payload_not_treated_as_local_code(self):
        self.assertEqual(capture_failure(FeedError('secret'),'market_protocol',None)['code'],
            'UNCLASSIFIED_CAPTURE_ERROR')

    def test_legacy_storage_bounds_fail_before_writing_batch(self):
        now=datetime.now(timezone.utc).isoformat()
        trade=frame({'type':1,'target':'GatewayTrade','arguments':['MNQ',
            {'symbolId':'F.US.MNQ','timestamp':now,'price':100,'volume':2,'type':0}]})
        with patch('pilot.orderflow_collect.receipt_limit',return_value=1):
            result=self.run_capture([trade])
            self.assertEqual(result['failure']['code'],'CAPTURE_BYTE_BOUND')
            self.assertEqual(result['receipts'],0)
        with patch('pilot.orderflow_collect.shutil.disk_usage',return_value=SimpleNamespace(free=0)):
            result=self.run_capture([trade])
            self.assertEqual(result['failure']['code'],'CAPTURE_FREE_SPACE_BOUND')
            self.assertEqual(result['receipts'],0)

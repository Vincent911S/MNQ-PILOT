from copy import deepcopy
import unittest
from unittest.mock import patch

from pilot.practice_recovery_check import collect, safe_rows
from pilot.practice_preflight import ReadOnlyPracticeClient
from pilot.projectx import ProjectXError
from test_practice_candidate import NOW, POLICY, snapshot


class RecoveryTests(unittest.TestCase):
    def test_mutations_and_permission_activation_are_denied(self):
        api = ReadOnlyPracticeClient('test', 'test')
        for route in ('Order/place', 'Order/cancel', 'Order/modify', 'Position/closeContract'):
            for method in (api.call,api._request):
                with self.assertRaises(ProjectXError):
                    method(route, {'accountId': POLICY.account_id})
        with self.assertRaises(ProjectXError):api.verify_practice(POLICY.account_id)

    def test_fields_are_bounded_and_unknown_strings_redacted(self):
        row={'id':1,'accountId':123,'contractId':POLICY.contract_id,'customTag':'private-free-text',
             'fillVolume':None,'filledPrice':None,'token':'secret','unexpected':'secret',
             'creationTimestamp':'secret','limitPrice':float('nan')}
        data=safe_rows([row],'orders',POLICY,set())[0]
        self.assertNotIn('token',data);self.assertNotIn('unexpected',data)
        self.assertEqual(data['customTag'],'[redacted_string]')
        self.assertEqual(data['creationTimestamp'],'[invalid_timestamp]')
        self.assertIsNone(data['fillVolume'])
        self.assertEqual(data['limitPrice'],{'invalid_number':True})

    def test_validation_failure_is_retained_and_other_reads_continue(self):
        s=deepcopy(snapshot());s['orders'][1]['fillVolume']=None
        class FakeAPI:
            def __init__(self):self.calls=[]
            def accounts(self):return [{'id':123,'name':POLICY.account_name,'balance':150000.,'simulated':True,'canTrade':True}]
            def call(self,route,payload):
                self.calls.append(route)
                key={'Order/search':'orders','Order/searchOpen':'open','Trade/search':'trades',
                     'Position/searchOpen':'positions'}[route]
                return {'success':True,'errorCode':0,'orders' if key=='open' else key:s[key]}
        api=FakeAPI()
        report=collect(api,POLICY,NOW,{'pilot-candidate-test'},clock=lambda:NOW)
        self.assertEqual(len(api.calls),8)
        self.assertFalse(report['orders_enabled']);self.assertFalse(report['automatic_resume'])
        first=report['reads'][0]
        self.assertEqual(first['validation'],'FAIL')
        self.assertEqual(first['validation_error'],'fillVolume is invalid')
        self.assertIsNone(first['rows'][1]['fillVolume'])
        self.assertTrue(any(r.get('validation')=='PASS' for r in report['reads']))

    def test_transport_error_prose_is_not_saved(self):
        class FakeAPI:
            def accounts(self):return [{'id':123,'name':POLICY.account_name,'balance':150000.,'simulated':True,'canTrade':True}]
            def call(self,*args):raise RuntimeError('private token value')
        report=collect(FakeAPI(),POLICY,NOW,set(),clock=lambda:NOW)
        self.assertTrue(all(r['request_error']=='RuntimeError' for r in report['reads']))
        self.assertNotIn('private token',str(report))


if __name__=='__main__':unittest.main()

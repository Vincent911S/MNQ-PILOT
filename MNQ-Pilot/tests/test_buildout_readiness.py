import unittest

from pilot.buildout_readiness import buildout_readiness


class BuildoutReadinessTests(unittest.TestCase):
    def test_empty_evidence_does_not_invent_progress(self):
        result = buildout_readiness({})
        self.assertEqual(result['status'], 'not_accepted')
        self.assertEqual(result['stages'][0]['state'], 'pending')
        self.assertIn('No verified session count', result['stages'][1]['evidence'])
        self.assertFalse(result['execution_authorized'])

    def test_archived_receipts_are_evidence_not_live_acceptance(self):
        result = buildout_readiness({'status': 'archived', 'source': {
            'complete_read': True, 'integrity': 'finalized_bytes_verified'}})
        self.assertEqual(result['stages'][0]['state'], 'evidence_available')
        self.assertIn('not a live-provider check', result['stages'][0]['evidence'])

    def test_complete_reports_cannot_authorize_promotion_or_execution(self):
        result = buildout_readiness({'execution_authorized': True, 'promotion_eligible': True,
            'pipeline': {'status': 'research_only', 'eligible_sessions': 20, 'required_sessions': 15,
                         'research_report': {'status': 'research_only'}},
            'shadow': {'status': 'archived', 'observations': 300}})
        self.assertEqual(result['stages'][1]['state'], 'evidence_available')
        self.assertEqual(result['stages'][2]['state'], 'evidence_available')
        self.assertEqual(result['stages'][-2]['state'], 'requires_approval')
        self.assertEqual(result['stages'][-1]['state'], 'requires_provider_evidence')
        self.assertFalse(result['execution_authorized'])
        self.assertFalse(result['promotion_eligible'])

    def test_invalid_and_incomplete_data_stay_blocked(self):
        result = buildout_readiness({'status': 'invalid',
            'pipeline': {'status': 'invalid', 'eligible_sessions': True, 'required_sessions': 15},
            'shadow': {'status': 'invalid', 'observations': 100}})
        self.assertEqual([s['state'] for s in result['stages'][:3]], ['invalid']*3)
        self.assertIn('No verified session count', result['stages'][1]['evidence'])

    def test_local_vwap_is_not_external_tradingview_evidence(self):
        result = buildout_readiness({'references': {'tradingview_vwap': {
            'status': 'available', 'source': 'Local', 'values': [1]}}})
        self.assertEqual(result['stages'][3]['state'], 'pending')

    def test_live_trades_do_not_hide_invalid_depth(self):
        result = buildout_readiness({'status': 'live', 'source': {'complete_read': True},
            'liquidity': {'status': 'invalid', 'reason': 'LOCKED_OBSERVED_BOOK'}})
        self.assertEqual(result['stages'][0]['state'], 'evidence_available')
        self.assertEqual(result['stages'][4]['state'], 'invalid')
        self.assertEqual(result['stages'][4]['evidence'], 'LOCKED_OBSERVED_BOOK')
        self.assertIn('depth sequence', result['next_action'])


if __name__ == '__main__':
    unittest.main()

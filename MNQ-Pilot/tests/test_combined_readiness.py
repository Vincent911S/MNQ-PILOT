import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.combined_readiness import readiness
from pilot.practice_policy import PracticeFault


class ReadinessTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)
        self.run=self.root/'reports/combined-shadow/combined-20261014T100522Z-4e3abdc9'
        self.run.mkdir(parents=True)

    def replay(self):
        folder=self.run/'replay-test';folder.mkdir()
        path=folder/'result.json';path.write_text('{}')
        return path

    def test_absent_evidence_never_implies_ready(self):
        report=readiness(self.root)
        self.assertFalse(report['engineering_shadow_verified'])
        self.assertEqual(report['status'],'blocked')
        self.assertFalse(report['orders_enabled'])
        self.assertFalse(report['practice_activation_allowed'])

    def test_no_run_returns_actionable_blocker_without_creating_files(self):
        with tempfile.TemporaryDirectory() as empty:
            report=readiness(empty)
            self.assertEqual(report['blockers'],['NO_COMBINED_SHADOW_RUN'])
            self.assertEqual(list(Path(empty).iterdir()),[])

    def test_actual_acceptance_validator_is_required_and_failure_is_sanitized(self):
        path=self.replay()
        with patch('pilot.combined_readiness.validate_shadow_result',side_effect=PracticeFault('secret fixture')) as check:
            report=readiness(self.root)
        check.assert_called_once_with(self.root.resolve(),path.resolve())
        self.assertFalse(report['engineering_shadow_verified'])
        self.assertNotIn('secret fixture',json.dumps(report))

    def test_valid_replay_still_needs_account_preview_and_exact_local_approval(self):
        self.replay()
        with patch('pilot.combined_readiness.validate_shadow_result',return_value={'fills':2}):
            report=readiness(self.root)
        self.assertTrue(report['engineering_shadow_verified'])
        self.assertEqual(report['status'],'offline_evidence_ready_for_local_preview')
        self.assertEqual(len(report['required_local_steps']),4)
        self.assertFalse(report['practice_activation_allowed'])

    def test_open_censored_outcome_cannot_be_hidden_by_a_good_replay(self):
        self.replay()
        live=self.run/'live-simulation.json'
        content=json.dumps({'status':'stopped','orders_enabled':False,
            'reason':'QUOTE_SIDE_TIMING_INVALID','results':[{'variant':'kronos',
                'censored':True,'open_orders':2,'open_positions':1}]})
        live.write_text(content)
        with patch('pilot.combined_readiness.validate_shadow_result',return_value={'fills':2}):
            report=readiness(self.root)
        self.assertEqual(report['status'],'blocked')
        self.assertIn('LIVE_OUTCOMES_UNRESOLVED_OR_CENSORED',report['blockers'])
        self.assertEqual(live.read_text(),content)

    def test_malformed_live_evidence_blocks_even_with_valid_replay(self):
        self.replay();(self.run/'live-simulation.json').write_text('{')
        with patch('pilot.combined_readiness.validate_shadow_result',return_value={'fills':2}):
            report=readiness(self.root)
        self.assertIn('LIVE_EVIDENCE_INVALID',report['blockers'])

    def test_run_outside_retained_folder_rejected(self):
        with self.assertRaises(ValueError):readiness(self.root,self.root)

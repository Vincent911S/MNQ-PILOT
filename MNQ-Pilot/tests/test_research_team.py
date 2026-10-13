"""Offline evidence, bounded dispatch and dashboard isolation for the research team."""
import copy
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.learned_data import write_json, sha256_file
from pilot.research_team import run_cycle, team_document, checked_output, TeamLimits
from pilot.research_team_evidence import build_packet, read_json
from pilot.research_supervisor import ModelUncertainError


def evidence(root):
    stamp = datetime(2020, 1, 6, tzinfo=timezone.utc)
    data = {'schema_version': 1, 'contract_id': 'CON.F.US.MNQ.H20', 'interval_seconds': 60,
        'source_status': 'synthetic', 'source': {'origin': 'fixture', 'availability_basis': 'fixture_close'},
        'bars': [{'timestamp': (stamp+timedelta(minutes=i)).isoformat(),
            'available_at': (stamp+timedelta(minutes=i+1)).isoformat(),
            'open': 20000, 'high': 20001, 'low': 19999, 'close': 20000, 'volume': 20} for i in range(20)]}
    candles = root/'candles.json'; write_json(candles, data)
    digest = sha256_file(candles)
    k = root/'kronos'; k.mkdir()
    write_json(k/'plan.json', {'schema_version': 1, 'method': 'kronos-frozen-causal-candle-close-v1',
        'input_sha256': digest, 'contract_id': data['contract_id'], 'execution_authorized': False})
    write_json(k/'backend.json', {'name': 'synthetic_fixture_not_actual_Kronos'})
    write_json(k/'predictions.json', {'predictions': [{'predicted_close': 20001, 'actual_close': 20000,
        'persistence_close': 20000, 'linear_drift_close': 20002, 'label_available_at': data['bars'][-1]['available_at']}]})
    write_json(k/'report.json', {'status': 'exploratory_complete', 'promotion_eligible': False, 'windows': 1,
        'metrics': {name: {'close_mae_points': value} for name, value in [('kronos', 1), ('persistence', 0), ('linear_drift', 2)]},
        **{key: sha256_file(k/name) for key, name in [('plan_sha256','plan.json'),
            ('backend_sha256','backend.json'), ('predictions_sha256','predictions.json')]}})
    n = root/'nautilus'; n.mkdir()
    write_json(n/'manifest.json', {'schema_version': 1, 'scope': 'offline_research_only',
        'input_sha256': digest, 'source_contract_id': data['contract_id'],
        'execution_approved': False, 'promotion_approved': False, 'policy_version': 'fixed-one-round-trip-v1',
        'config': {'commission_per_side_usd': '.75'}})
    write_json(n/'result.json', {'position_state': 'flat_verified_by_cache', 'policy': {'fill_events': [
        {'side': 'BUY', 'quantity': '1', 'price': '20000'}, {'side': 'SELL', 'quantity': '1', 'price': '20001'}]}})
    write_json(n/'status.json', {'status': 'completed', 'input_sha256': digest,
        'manifest_sha256': sha256_file(n/'manifest.json'), 'result_sha256': sha256_file(n/'result.json')})
    return candles, k, n


class FakeModel:
    identity = {'model': 'synthetic_test_double', 'digest': 'a'*64}

    def __init__(self): self.calls = []

    def generate(self, prompt, **kwargs):
        self.calls.append(prompt)
        return {'stance': 'no_proposal', 'summary': 'Further independent evidence is needed.',
                'evidence_ids': ['kronos', 'nautilus'], 'uncertainties': ['Limited sample'],
                'next_tests': ['Collect later sessions and compare baselines']}


class ResearchTeamTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.paths = evidence(self.root)
        self.packet = build_packet(*self.paths)

    def test_packet_joins_identical_sources_and_recomputes_metrics(self):
        self.assertEqual(self.packet['kronos']['mae_points'], 1)
        self.assertEqual(self.packet['nautilus']['simulated_net_usd'], .5)
        self.assertEqual(self.packet['news']['status'], 'unavailable')
        self.assertFalse(self.packet['controls_trading'])

    def test_mismatched_source_or_tampered_report_rejected(self):
        path = self.paths[1]/'plan.json'
        value, _ = read_json(path); value['input_sha256'] = 'b'*64
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, 'binding'):
            build_packet(*self.paths)

    def test_report_numbers_are_not_trusted_without_prediction_check(self):
        path = self.paths[1]/'report.json'
        value, _ = read_json(path); value['metrics']['kronos']['close_mae_points'] = 999
        path.write_text(json.dumps(value))
        with self.assertRaisesRegex(ValueError, 'metric'):
            build_packet(*self.paths)

    def test_different_policy_with_valid_hash_is_not_mislabeled_as_plumbing(self):
        manifest_path = self.paths[2]/'manifest.json'
        manifest, _ = read_json(manifest_path)
        manifest['policy_version'] = 'different-trading-policy'
        manifest_path.write_text(json.dumps(manifest))
        status_path = self.paths[2]/'status.json'
        status, _ = read_json(status_path)
        status['manifest_sha256'] = sha256_file(manifest_path)
        status_path.write_text(json.dumps(status))
        with self.assertRaisesRegex(ValueError, 'binding'):
            build_packet(*self.paths)

    def test_future_outcomes_cannot_enter_review(self):
        with self.assertRaisesRegex(ValueError, 'available'):
            build_packet(*self.paths, now=datetime(2019, 1, 1, tzinfo=timezone.utc))

    def test_disabled_model_records_real_packet_without_fake_reports(self):
        run_cycle(self.root, self.packet)
        doc = team_document(self.root)
        self.assertEqual(doc['status'], 'blocked')
        self.assertIsNone(doc['proposal'])
        self.assertTrue(all(n['status'] == 'pending' for n in doc['nodes']))

    def test_six_roles_cite_bound_evidence_and_manager_sees_debate(self):
        fake = FakeModel()
        run = run_cycle(self.root, self.packet, fake)
        doc = team_document(self.root)
        self.assertEqual(doc['status'], 'completed')
        self.assertEqual(len(fake.calls), 6)
        self.assertIn('"role": "bull"', fake.calls[-1])
        self.assertIn('"role": "bear"', fake.calls[-1])
        self.assertNotIn(str(self.root), fake.calls[0])
        self.assertFalse(doc['controls_trading'])
        self.assertEqual(doc['budgets']['calls_used'], 6)
        self.assertEqual(len(list((run.parent/'dispatches').glob('*.json'))), 6)

    def test_third_cycle_stops_at_persistent_daily_call_budget(self):
        fake = FakeModel()
        for _ in range(3): run_cycle(self.root, self.packet, fake)
        self.assertEqual(len(fake.calls), 12)
        self.assertEqual(len(list((self.root/'reports/research-team/dispatches').glob('*.json'))), 12)

    def test_prior_review_is_available_only_after_completion_and_only_to_manager(self):
        first = FakeModel(); run_cycle(self.root, self.packet, first)
        packet = {**self.packet, 'review_at': datetime.now(timezone.utc).isoformat()}
        second = FakeModel(); run_cycle(self.root, packet, second)
        self.assertNotIn('prior_review', second.calls[0])
        self.assertIn('prior_unvalidated_research_proposal', second.calls[-1])
        self.assertEqual(team_document(self.root)['status'], 'completed')

    def test_failure_codes_explain_local_bounds_without_leaking_exception_text(self):
        for message,code in [('Model output was truncated before completion','MODEL_OUTPUT_TRUNCATED'),
                             ('private provider diagnostic must not be copied','ValueError')]:
            fake=FakeModel()
            fake.generate=lambda *a,**k: (_ for _ in ()).throw(ValueError(message))
            run=run_cycle(self.root,self.packet,fake)
            status,_=read_json(run/'status.json')
            self.assertEqual(status['failure_code'],code)
            self.assertNotIn(message,(run/'status.json').read_text())

    def test_unknown_action_fields_and_false_citations_rejected(self):
        output = FakeModel().generate('')
        for change in ({'place_order': True}, {'evidence_ids': ['invented']}, {'uncertainties': []}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                checked_output({**output, **change}, self.packet['evidence_ids'])

    def test_invalid_model_output_preserved_no_followup_calls(self):
        fake = FakeModel()
        fake.generate = lambda *a, **k: {'place_order': True}
        run = run_cycle(self.root, self.packet, fake)
        self.assertEqual(read_json(run/'status.json')[0]['status'], 'failed')
        self.assertTrue((run/'market-response.json').exists())
        self.assertFalse((run.parent/'dispatch-lock.json').exists())

    def test_uncertain_dispatch_retains_lock_and_blocks_other_runs(self):
        fake = FakeModel()
        fake.generate = lambda *a, **k: (_ for _ in ()).throw(ModelUncertainError())
        run = run_cycle(self.root, self.packet, fake)
        self.assertTrue((run.parent/'dispatch-lock.json').exists())
        next_fake = FakeModel()
        second = run_cycle(self.root, self.packet, next_fake)
        self.assertEqual(next_fake.calls, [])
        self.assertEqual(read_json(second/'status.json')[0]['status'], 'blocked')

    def test_source_changed_during_model_call_prevents_final_proposal(self):
        fake = FakeModel(); original = fake.generate
        def generate(*args, **kwargs):
            result = original(*args, **kwargs)
            self.paths[0].write_text('{}')
            return result
        fake.generate = generate
        run = run_cycle(self.root, self.packet, fake)
        doc = read_json(run/'status.json')[0]
        self.assertEqual(doc['status'], 'failed')
        self.assertIsNone(doc['proposal'])

    def test_dashboard_detects_node_mutation_and_does_not_start_model(self):
        run = run_cycle(self.root, self.packet, FakeModel())
        (run/'market.json').write_text('{}')
        with patch('pilot.research_team_model.LocalTeamModel', side_effect=AssertionError('no model dispatch')):
            self.assertEqual(team_document(self.root)['status'], 'invalid')

    def test_missing_dashboard_does_not_create_storage(self):
        untouched = self.root/'other'
        self.assertEqual(team_document(untouched)['status'], 'not_started')
        self.assertFalse(untouched.exists())

    def test_resource_limits_reject_bool_or_unbounded_values(self):
        for args in ({'calls_per_day': 20}, {'call_seconds': True}, {'output_tokens_per_call': 9999}):
            with self.assertRaises(ValueError): TeamLimits(**args)


class LocalModelBoundaryTests(unittest.TestCase):
    def test_unapproved_endpoint_never_dispatches(self):
        from pilot.research_team_model import request
        with patch('urllib.request.build_opener', side_effect=AssertionError('no network')):
            with self.assertRaises(ValueError): request('pull')

    def test_model_digest_change_rejected(self):
        from pilot.research_team_model import LocalTeamModel
        model = object.__new__(LocalTeamModel)
        model.identity = {'model': 'pinned', 'digest': 'a'*64}
        with patch('pilot.research_team_model.request', return_value={'models': [{'name': 'pinned', 'digest': 'b'*64}]}):
            with self.assertRaisesRegex(ValueError, 'digest'): model.verify()

    def test_oversized_prompt_stops_before_inference(self):
        from pilot.research_team_model import LocalTeamModel
        model = object.__new__(LocalTeamModel)
        with patch.object(model, 'verify'), patch('multiprocessing.get_context', side_effect=AssertionError('no worker')):
            with self.assertRaises(ValueError):
                model.generate('x'*14001, schema={}, deadline_seconds=1, max_response_bytes=1024, num_predict=256)


if __name__ == '__main__': unittest.main()

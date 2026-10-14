import copy
from datetime import datetime, timezone, timedelta
import json
from pathlib import Path
import tempfile
import unittest
import threading
from unittest.mock import patch

from pilot.research_live import (AdvisoryService, LiveLimits, eligible, freeze_packet,
                                  live_prompt, automatic_document, market_watch)
from pilot.research_team import run_cycle, team_document, _reserve, TeamLimits
from pilot.research_team_evidence import read_json, revalidate
from pilot.learned_data import write_json


def document(now):
    return {'status': 'live', 'as_of': now.isoformat(), 'source': {
        'run_id': 'orderflow-20261013T010000Z-12345678', 'contract_id': 'CON.F.US.MNQ.Z26',
        'connection_id': 'one', 'last_at': now.isoformat(), 'complete_read': True,
        'integrity': 'prefix_only', 'prefix_bytes': 300, 'receipt_sha256': 'a'*64},
        'candles': [{'timestamp': (now-timedelta(minutes=1)).isoformat(), 'complete': True,
                     'open': 100, 'high': 101, 'low': 99, 'close': 100, 'volume': 5}],
        'features': {'delta': {'status': 'ready', 'value': 5}, 'depth': {'status': 'invalid', 'value': 22}},
        'liquidity': {'status': 'invalid', 'reason': 'CROSSED_CANDIDATE_BOOK'}, 'coverage': {}}


class Model:
    identity = {'model': 'test_double', 'digest': 'a'*64}
    def __init__(self): self.prompts = []
    def generate(self, prompt, **kwargs):
        self.prompts.append(prompt)
        return {'stance': 'unknown', 'summary': 'Wait for independent confirmation.',
                'evidence_ids': ['market'], 'uncertainties': ['Missing news'],
                'next_tests': ['Observe another completed candle']}


class LiveResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.now = datetime.now(timezone.utc)
        self.doc = document(self.now)

    def packet(self):
        return freeze_packet(self.doc, self.root/'evidence', self.now)

    def test_rejects_archived_stale_future_partial_and_other_scopes(self):
        self.assertTrue(eligible(self.doc, self.now))
        for field, value in [('status', 'archived'), ('as_of', (self.now+timedelta(seconds=1)).isoformat())]:
            bad = copy.deepcopy(self.doc); bad[field] = value
            self.assertFalse(eligible(bad, self.now))
        for field, value in [('complete_read', False), ('integrity', 'verified'),
                             ('run_id', 'practice-run-20261013T010000Z-12345678'),
                             ('last_at', (self.now-timedelta(seconds=16)).isoformat())]:
            bad = copy.deepcopy(self.doc); bad['source'][field] = value
            self.assertFalse(eligible(bad, self.now))

    def test_snapshot_is_immutable_and_invalid_depth_not_zero(self):
        packet = self.packet()
        self.assertIsNone(packet['market']['features']['depth']['value'])
        self.assertEqual(packet['market']['features']['delta']['value'], 5)
        self.doc['features']['delta']['value'] = 999
        self.assertEqual(packet['market']['features']['delta']['value'], 5)
        revalidate(packet)
        Path(next(iter(packet['source_hashes']))).write_text('{}')
        with self.assertRaises(ValueError): revalidate(packet)

    def test_requires_completed_candle(self):
        self.doc['candles'][0]['complete'] = False
        with self.assertRaises(ValueError): self.packet()

    def test_live_generation_schema_is_compact_without_increasing_tokens(self):
        model=Model();schemas=[];original=model.generate
        def generate(*args,**kwargs):
            schemas.append(kwargs['schema'])
            self.assertEqual(kwargs['num_predict'],768)
            return original(*args,**kwargs)
        model.generate=generate
        run=run_cycle(self.root,self.packet(),model,limits=LiveLimits(),guard=lambda packet:None)
        self.assertEqual(read_json(run/'status.json')[0]['status'],'completed')
        self.assertEqual(schemas[0]['properties']['summary']['maxLength'],400)
        self.assertEqual(schemas[0]['properties']['uncertainties']['maxItems'],2)

    def test_oversized_live_response_cannot_become_manager_proposal(self):
        model=Model();original=model.generate
        model.generate=lambda *args,**kwargs:{**original(*args,**kwargs),'summary':'x'*401}
        run=run_cycle(self.root,self.packet(),model,limits=LiveLimits(),guard=lambda packet:None)
        status=read_json(run/'status.json')[0]
        self.assertEqual(status['status'],'failed');self.assertIsNone(status['proposal'])
        self.assertTrue((run/'market-response.json').exists())

    def test_independent_analysts_and_actual_debate_context(self):
        packet = self.packet()
        prior = [{'role': 'market', 'output': {'summary': 'sentinel_prior_report'}}]
        self.assertNotIn('sentinel_prior_report', live_prompt('flow', packet, prior))
        self.assertIn('sentinel_prior_report', live_prompt('bear', packet, prior))
        self.assertIn('sentinel_prior_report', live_prompt('manager', packet, prior))

    def test_shared_feature_snapshot_and_large_reports_fit_context(self):
        from pilot.orderflow_workspace import OrderflowWorkspace
        from pilot.market_data import TradeEvent
        workspace = OrderflowWorkspace('CON.F.US.MNQ.Z26', 'fixture')
        for i in range(241):
            at = self.now-timedelta(seconds=(240-i)*5)
            workspace.apply_trade(TradeEvent(workspace.contract_id, 'fixture', i+1, at, at,
                                            20000+(i%9)*.25, 1, 1), at)
        doc = workspace.snapshot(self.now)
        doc['source'].update(self.doc['source'])
        packet = freeze_packet(doc, self.root/'real-shape', self.now)
        packet['market']['depth_status'] = 'ready'
        packet['market']['depth_publication'] = {'basis': 'last_complete_local_message',
            'pending_update': True, 'receipt_watermark': 1000000}
        packet['historical_context'] = {'status': 'available', 'method': 'mnq-earlier-session-ohlcv-v1',
            'contract_id': 'CON.F.US.MNQ.Z26', 'summary': {'bars': 1440, 'open': 30000,
            'high': 31000, 'low': 29000, 'close': 30100, 'change_points': 100, 'volume': 1234567,
            'start': self.now.isoformat(), 'last_bar': self.now.isoformat(),
            'basis': 'completed_ohlcv_not_trade_flow'}, 'csv_sha256': 'a'*64,
            'calendar_digest': 'b'*64, 'available_at': self.now.isoformat(),
            'requested_start': self.now.isoformat(), 'requested_end': self.now.isoformat()}
        output = {'stance': 'unknown', 'summary': '測'*1500,
                  'evidence_ids': ['market', 'flow', 'quality'],
                  'uncertainties': ['測'*500]*8, 'next_tests': ['測'*500]*8}
        prompt = live_prompt('manager', packet, [{'role': str(i), 'output': output} for i in range(5)])
        self.assertLessEqual(len(prompt.encode('utf-8')), 14000)
        self.assertIn('READY empirical resting-depth metrics', prompt)
        packet['market']['depth_status'] = 'invalid'
        self.assertIn('Resting depth is not ready', live_prompt('flow', packet, []))
        self.assertIn('bounded_excerpt_full_report_retained', prompt)
        self.assertEqual(packet['candles']['count'], 12)

    def test_live_requires_explicit_profile_and_guard(self):
        with self.assertRaises(ValueError): run_cycle(self.root, self.packet(), Model())
        with self.assertRaises(ValueError): run_cycle(self.root, self.packet(), Model(), limits=LiveLimits())

    def test_prompt_tables_preserve_every_value_and_original_packet(self):
        from pilot.research_live import compact_live_evidence
        packet = self.packet()
        packet['market']['candles'] *= 12
        packet['market']['features']['delta']['value'] = 0.12345678901234567
        original = copy.deepcopy(packet)
        compact = compact_live_evidence(packet)
        candles = compact['market']['candles']
        self.assertEqual([dict(zip(candles['columns'], row)) for row in candles['rows']],
                         packet['market']['candles'])
        features = compact['market']['features']
        self.assertEqual({name: dict(zip(features['columns'], row))
                          for name, row in features['rows'].items()}, packet['market']['features'])
        self.assertEqual(packet, original)
        packet['market']['candles'][0] = {'timestamp': 'different-schema'}
        self.assertEqual(compact_live_evidence(packet)['market']['candles'], packet['market']['candles'])

    def test_live_prompt_retained_and_oversize_evidence_never_dispatched(self):
        import hashlib
        model = Model()
        run = run_cycle(self.root, self.packet(), model, limits=LiveLimits(), guard=lambda p: None)
        saved = read_json(run/'manager-prompt.json')[0]
        self.assertEqual(saved['prompt'], model.prompts[-1])
        self.assertEqual(saved['utf8_bytes'], len(saved['prompt'].encode('utf-8')))
        self.assertEqual(saved['sha256'], hashlib.sha256(saved['prompt'].encode()).hexdigest())
        packet = self.packet()
        packet['limitations'] = ['測'*15000]
        model = Model()
        run = run_cycle(self.root, packet, model, limits=LiveLimits(), guard=lambda p: None)
        self.assertEqual(read_json(run/'status.json')[0]['failure_code'], 'PROMPT_BYTE_BOUND')
        self.assertTrue((run/'market-prompt.json').exists())
        self.assertEqual(model.prompts, [])

    def test_six_reports_persist_and_expire(self):
        packet = self.packet(); model = Model()
        run = run_cycle(self.root, packet, model, limits=LiveLimits(), guard=lambda p: None)
        self.assertEqual(read_json(run/'status.json')[0]['status'], 'completed')
        self.assertEqual(len(model.prompts), 6)
        # Without active source heartbeat, saved opinions are never represented as live.
        self.assertEqual(team_document(self.root)['status'], 'stale')
        state = {'status': 'cooldown', 'source_fresh': True, 'controls_trading': False, 'updated_at': self.now.isoformat(),
                 'source': [self.doc['source'][k] for k in ('run_id', 'contract_id', 'connection_id')]}
        write_json(self.root/'reports/research-team/automatic-state.json', state)
        self.assertEqual(team_document(self.root, self.now)['status'], 'completed')
        self.assertIsNone(team_document(self.root, self.now+timedelta(seconds=181))['proposal'])

    def test_guard_failure_retains_raw_response_and_stops_later_roles(self):
        calls = []
        def guard(packet):
            calls.append(1)
            if len(calls) == 2: raise ValueError('expired')
        run = run_cycle(self.root, self.packet(), Model(), limits=LiveLimits(), guard=guard)
        self.assertTrue((run/'market-response.json').exists())
        self.assertFalse((run/'flow-response.json').exists())
        self.assertEqual(read_json(run/'status.json')[0]['status'], 'failed')
        self.assertFalse((run.parent/'dispatch-lock.json').exists())

    def test_manual_and_auto_share_dispatch_lock(self):
        folder = self.root/'reports/research-team'; folder.mkdir(parents=True)
        write_json(folder/'dispatch-lock.json', {'run_id': 'existing'})
        model = Model()
        run = run_cycle(self.root, self.packet(), model, limits=LiveLimits(), guard=lambda p: None)
        self.assertEqual(read_json(run/'status.json')[0]['status'], 'blocked')
        self.assertEqual(model.prompts, [])
        self.assertTrue((folder/'dispatch-lock.json').exists())

    def test_separate_budgets_preserve_manual_reservations(self):
        folder = self.root/'budget'; folder.mkdir()
        for i in range(12): _reserve(folder, Path('manual'), 'market', 'x', TeamLimits(), self.now)
        _reserve(folder, Path('live'), 'market', 'x', LiveLimits(), self.now)
        self.assertEqual(len(list((folder/'dispatches').glob('*.json'))), 12)
        with self.assertRaises(ValueError): _reserve(folder, Path('manual'), 'market', 'x', TeamLimits(), self.now)

    def test_guard_checks_source_identity_freshness_and_stop(self):
        service = AdvisoryService(self.root, Model())
        service.latest = self.doc
        packet = self.packet(); service.guard(packet)
        service.latest['source']['connection_id'] = 'two'
        with self.assertRaises(ValueError): service.guard(packet)
        service.latest = document(self.now); service.stop.set()
        with self.assertRaises(ValueError): service.guard(packet)

    def test_restart_preserves_cooldown_and_source_dispatch(self):
        service = AdvisoryService(self.root, Model())
        state = {'last_started_at': self.now.isoformat(), 'last_evidence_key': ['preserved']}
        write_json(service.state_path, state)
        resumed = AdvisoryService(self.root, Model())
        self.assertEqual(resumed.last_start, self.now)
        self.assertEqual(resumed.last_key, ['preserved'])

    def test_budget_validation_and_heartbeat_expiry(self):
        with self.assertRaises(ValueError): LiveLimits(calls_per_day=8641)
        with self.assertRaises(ValueError): LiveLimits(call_seconds=True)
        self.assertEqual(automatic_document(self.root)['status'], 'disabled')

    def test_single_worker_coalesces_new_data_and_respects_cooldown(self):
        class Repository:
            def runs(inner): return [(self.root/self.doc['source']['run_id'], self.root/'receipts.jsonl')]
            def document(inner, selected): return copy.deepcopy(self.doc)
        service = AdvisoryService(self.root, Model(), Repository())
        release = threading.Event(); entered = threading.Event(); calls = []
        def execute(packet):
            calls.append(packet); entered.set(); release.wait(5)
        service.execute = execute
        try:
            service.tick(self.now)
            self.assertTrue(entered.wait(2))
            original = service.worker
            self.doc['candles'][-1]['close'] = 101
            service.tick(self.now+timedelta(seconds=1))
            self.assertIs(service.worker, original)
            self.assertEqual(len(calls), 1)
            release.set(); original.join(2)
            service.tick(self.now+timedelta(seconds=2))
            self.assertEqual(len(calls), 1)
            later = self.now+timedelta(seconds=61)
            self.doc = document(later)
            service.tick(later); service.worker.join(2)
            self.assertEqual(len(calls), 2)
        finally:
            release.set()
            if service.worker: service.worker.join(6)

    def test_watch_projects_classified_pressure_without_forecast_or_missing_values(self):
        self.doc['features'].update({
            'delta_ratio_60s': {'status': 'ready', 'value': .2, 'units': 'ratio'},
            'price_change_60s': {'status': 'ready', 'value': -2, 'units': 'points'}})
        watch = market_watch(self.doc, self.now)
        self.assertEqual((watch['buy_pct'], watch['sell_pct']), (60, 40))
        self.assertEqual(watch['movement'], 'falling')
        self.assertIsNone(watch['observed_atr_14'])
        self.assertFalse(watch['controls_trading'])
        for bad in (None, float('nan'), 1.01, True):
            self.doc['features']['delta_ratio_60s']['value'] = bad
            self.assertIsNone(market_watch(self.doc, self.now)['buy_pct'])
        self.doc['features']['delta_ratio_60s']['value'] = .2
        self.doc['features']['delta_ratio_60s']['status'] = 'unavailable'
        self.assertIsNone(market_watch(self.doc, self.now)['buy_pct'])
        self.assertIsNone(market_watch(self.doc, self.now+timedelta(seconds=16))['price_change_60s'])

    def test_continuous_budget_counts_legacy_and_daily_reservations(self):
        folder = self.root/'budget'; folder.mkdir()
        legacy = folder/'live-dispatches-v1'; legacy.mkdir()
        day = self.now.date().isoformat()
        write_json(legacy/'old.json', {'day_utc': day, 'reserved_tokens': 10})
        limits = LiveLimits(calls_per_day=2)
        _reserve(folder, Path('live'), 'market', 'x', limits, self.now)
        with self.assertRaises(ValueError): _reserve(folder, Path('live'), 'flow', 'x', limits, self.now)
        tomorrow = self.now+timedelta(days=1)
        _reserve(folder, Path('live'), 'market', 'x', limits, tomorrow)
        self.assertTrue((legacy/'old.json').exists())
        self.assertEqual(len(list((legacy/day).glob('*.json'))), 1)

    def test_old_archive_does_not_disable_latest_review(self):
        folder = self.root/'reports/research-team'; folder.mkdir(parents=True)
        for i in range(1001): (folder/('team-20260101T000000Z-'+format(i, '08x'))).mkdir()
        run_cycle(self.root, self.packet(), Model(), limits=LiveLimits(), guard=lambda p: None)
        self.assertEqual(team_document(self.root)['status'], 'stale')

    def test_invalidated_source_cancels_without_retrying_same_packet(self):
        from pilot.research_live import AdvisoryUnavailable
        model = Model()
        def guard(packet): raise AdvisoryUnavailable('Advisory source changed')
        run = run_cycle(self.root, self.packet(), model, limits=LiveLimits(), guard=guard)
        self.assertEqual(read_json(run/'status.json')[0]['status'], 'cancelled')
        self.assertEqual(model.prompts, [])

    def test_real_poll_uses_clock_after_repository_snapshot(self):
        after = self.now+timedelta(seconds=1)
        class Repository:
            def runs(inner): return [(self.root/self.doc['source']['run_id'], self.root/'receipts.jsonl')]
            def document(inner, selected): return document(after)
        service = AdvisoryService(self.root, Model(), Repository())
        calls = []
        service.execute = calls.append
        with patch('pilot.research_live.datetime') as clock:
            clock.now.side_effect = [self.now, after]
            service.tick()
        service.worker.join(2)
        self.assertEqual(len(calls), 1)
        self.assertTrue(service.state['source_fresh'])

    def test_module_launcher_uses_canonical_service_types(self):
        import runpy
        import warnings
        with warnings.catch_warnings():
            warnings.simplefilter('ignore', RuntimeWarning)
            namespace = runpy.run_module('pilot.research_live', run_name='launcher_test', alter_sys=True)
        main = namespace['main']
        # A noncanonical class must never be constructed by the CLI entry point.
        def wrong_service(*args, **kwargs):
            raise AssertionError('Noncanonical service from launcher module')
        main.__globals__['AdvisoryService'] = wrong_service
        with patch('sys.argv', ['research_live', '--start']), \
                patch('pilot.research_live.AdvisoryService') as service, \
                patch('pilot.research_team_model.LocalTeamModel') as model:
            main()
        service.assert_called_once()
        self.assertIs(service.call_args.args[1], model.return_value)
        service.return_value.serve.assert_called_once()


if __name__ == '__main__': unittest.main()

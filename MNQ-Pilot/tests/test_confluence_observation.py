from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.confluence_dataset import examples, build_dataset
from pilot.confluence_model import train_mlp
from pilot.confluence_observation import POLICY, ReceiptSampler, digest
from pilot.confluence_shadow import ShadowSamples, observe, run_shadow
from pilot.orderflow_service import WorkspaceRepository, apply_record
from pilot.market_data import TradeEvent
from pilot.orderflow_workspace import VERSION

AT = datetime(2026, 10, 8, 16, tzinfo=timezone.utc)
RUN = 'orderflow-20261008T160000Z-12345678'


def receipt(sequence, seconds=None):
    at = AT+timedelta(seconds=sequence-1 if seconds is None else seconds)
    event = TradeEvent('MNQZ26', 'parity', sequence, at, at, 1000+sequence*.25, 1, 1)
    return {'kind': 'trade', 'identity': event.metadata(), 'processed_at': at.isoformat()}


def artifact():
    model = train_mlp([{'classified_delta': -1.}, {'classified_delta': 1.}],
                      [-1., 1.], ['classified_delta'], seed=1, epochs=2)
    result = {'schema_version': 1, 'artifact_kind': 'confluence_shadow_model',
              'status': 'research_shadow_only', 'promotion_eligible': False,
              'feature_names': model['feature_names'], 'threshold': .6, 'model': model,
              'feature_version': VERSION, 'observation_policy': POLICY,
              'contract_ids': ['MNQZ26'], 'evaluation_sessions': ['2026-10-07']}
    return {**result, 'artifact_sha256': digest(result)}


class ReceiptObservationTests(unittest.TestCase):
    def replay_batches(self, root, records, chunk):
        path = root/'orderflow'/RUN/'receipts.jsonl'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'')
        observer = ShadowSamples()
        repository = WorkspaceRepository(root, receipt_observer=observer)
        result = []
        with patch.object(repository, '_workflow', side_effect=lambda value, now: value):
            for start in range(0, len(records), chunk):
                batch = records[start:start+chunk]
                with path.open('ab') as handle:
                    handle.write(''.join(json.dumps(v)+'\n' for v in batch).encode())
                document = repository.document(RUN, batch[-1]['processed_at'])
                result.extend(observer.drain(document))
        return result, path

    def test_poll_cadence_preserves_exact_feature_prefix_and_dataset_hashes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            records = [receipt(i+1) for i in range(190)]
            fast, path = self.replay_batches(root/'fast', records, 1)
            slow, _ = self.replay_batches(root/'slow', records, 90)
            self.assertEqual([s['sample_sha256'] for s in fast], [s['sample_sha256'] for s in slow])
            self.assertEqual([s['features'] for s in fast], [s['features'] for s in slow])
            rows, summary = examples(path)
            self.assertEqual(len(rows), 3)
            self.assertEqual([r['provenance']['sample_sha256'] for r in rows],
                             [s['sample_sha256'] for s in fast[:3]])
            self.assertEqual(summary['observation_policy'], POLICY)
            self.assertEqual(slow[0]['features']['classified_delta']['value'], 1)
            self.assertEqual(slow[1]['features']['classified_delta']['value'], 61)

    def test_catchup_never_becomes_fresh_by_later_poll_or_new_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            samples, _ = self.replay_batches(Path(directory), [receipt(i+1) for i in range(90)], 90)
            for sample in samples:
                self.assertEqual(observe(artifact(), sample, AT+timedelta(seconds=89))['reason'],
                                 'STALE_OR_FUTURE_FRAME')
            self.assertEqual(observe(artifact(), samples[0], AT)['status'], 'shadow_research_score')

    def test_gap_rejects_later_minute_without_claiming_exchange_loss(self):
        records = [receipt(i+1, i if i < 70 else i+20) for i in range(200)]
        with tempfile.TemporaryDirectory() as directory:
            samples, path = self.replay_batches(Path(directory), records, 30)
            rows, summary = examples(path)
            self.assertEqual(len(rows), 1)
            rejected = [s for s in samples if s['sample_reason']]
            self.assertTrue(rejected)
            self.assertEqual([s['sample_sha256'] for s in rejected],
                             [r['sample_sha256'] for r in summary['rejected_observations']])
            self.assertTrue(all(s['sample_reason'] == 'INCOMPLETE_RECEIPT_COVERAGE' for s in rejected))
            self.assertTrue(all(not s['coverage']['exchange_continuity_verified'] for s in samples))
            metadata = build_dataset([path], Path(directory)/'dataset.jsonl')
            self.assertEqual(metadata['source']['files'][0]['rejected_observations'], summary['rejected_observations'])

    def test_late_first_receipt_is_rejected_not_replaced_by_later_good_trade(self):
        first = receipt(1); first['processed_at'] = (AT+timedelta(seconds=3)).isoformat()
        sampler = ReceiptSampler(); engine = apply_record(None, first)
        rejected = sampler.capture(engine, first)
        self.assertEqual(rejected['sample_reason'], 'STALE_OR_FUTURE_FRAME')
        second = receipt(2, 4); engine = apply_record(engine, second)
        self.assertIsNone(sampler.capture(engine, second))

    def test_invalid_incomplete_archived_delivery_cannot_score_captured_prefix(self):
        for status, complete in (('invalid', True), ('archived', True), ('unavailable', False)):
            observer = ShadowSamples(); record = receipt(1)
            observer.capture(apply_record(None, record), record, {})
            sample = observer.drain({'status': status, 'source': {'complete_read': complete}})[0]
            self.assertEqual(observe(artifact(), sample, AT)['status'], 'blocked')

    def test_handoff_overflow_fails_without_silent_eviction(self):
        observer = ShadowSamples(); observer.MAX_PENDING = 1
        first = receipt(1); engine = apply_record(None, first)
        observer.capture(engine, first, {})
        second = receipt(2, 60); engine = apply_record(engine, second)
        with self.assertRaisesRegex(RuntimeError, 'bound'):
            observer.capture(engine, second, {})
        self.assertEqual(len(observer.pending), 1)

    def test_legacy_artifact_readable_but_policy_cannot_score_v2(self):
        model = artifact(); model.pop('artifact_sha256'); model.pop('observation_policy')
        model['artifact_sha256'] = digest(model)
        first = receipt(1); sampler = ReceiptSampler()
        sample = sampler.capture(apply_record(None, first), first)
        sample['source']['complete_read'] = True
        self.assertEqual(observe(model, sample, AT)['reason'], 'MODEL_OBSERVATION_POLICY_MISMATCH')

    def test_policy_metadata_cannot_relabel_legacy_rows(self):
        from pilot.confluence_research import load_dataset, ConfluenceResearchError
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            _, path = self.replay_batches(root, [receipt(i+1) for i in range(130)], 130)
            target = root/'dataset.jsonl'; build_dataset([path], target)
            lines = target.read_text().splitlines()
            meta = json.loads(lines[0]); meta['source']['observation_policy'] = 'other-policy'
            lines[0] = json.dumps(meta); target.write_text('\n'.join(lines)+'\n')
            with self.assertRaisesRegex(ConfluenceResearchError, 'policy'):
                load_dataset(target)

    def test_concurrent_append_is_deferred_to_next_frozen_read_prefix(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); path = root/'orderflow'/RUN/'receipts.jsonl'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(receipt(1))+'\n', newline='\n')
            first_size = path.stat().st_size
            observer = ShadowSamples(); repository = WorkspaceRepository(root, receipt_observer=observer)
            original = apply_record
            def append_while_reading(engine, row):
                with path.open('a', newline='\n') as handle:
                    handle.write(json.dumps(receipt(2))+'\n')
                return original(engine, row)
            with patch.object(repository, '_workflow', side_effect=lambda value, now: value):
                with patch('pilot.orderflow_service.apply_record', side_effect=append_while_reading):
                    first = repository.document(RUN, AT+timedelta(seconds=1))
                self.assertTrue(first['source']['complete_read'])
                self.assertEqual(first['source']['prefix_bytes'], first_size)
                self.assertEqual(first['coverage']['accepted'], 1)
                observer.drain(first)
                second = repository.document(RUN, AT+timedelta(seconds=1))
                self.assertTrue(second['source']['complete_read'])
                self.assertEqual(second['coverage']['accepted'], 2)

    def test_partial_and_future_prefixes_stay_incomplete(self):
        for suffix in ('partial', 'future'):
            with tempfile.TemporaryDirectory() as directory:
                root = Path(directory); path = root/'orderflow'/RUN/'receipts.jsonl'
                path.parent.mkdir(parents=True)
                tail = json.dumps(receipt(2, 60))+'\n' if suffix == 'future' else '{"kind":'
                path.write_text(json.dumps(receipt(1))+'\n'+tail, newline='\n')
                repository = WorkspaceRepository(root)
                with patch.object(repository, '_workflow', side_effect=lambda value, now: value):
                    document = repository.document(RUN, AT)
                self.assertFalse(document['source']['complete_read'])
                self.assertEqual(document['source']['read_pending_reason'],
                                 'future_receipt' if suffix == 'future' else 'partial_tail')
                self.assertEqual(document['status'], 'unavailable')
                self.assertEqual(document['coverage']['accepted'], 1)

    def test_slow_reader_scores_at_actual_delivery_clock(self):
        class SlowRepository:
            def __init__(self, reports, *, receipt_observer):
                self.observer = receipt_observer

            def document(self, run, now=None):
                row = receipt(1); engine = apply_record(None, row)
                self.observer.capture(engine, row, {'run_id': RUN})
                return {'status': 'live', 'source': {'complete_read': True}}

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); model = root/'model.json'
            model.write_text(json.dumps(artifact()))
            later = AT+timedelta(seconds=3)
            with patch('pilot.confluence_shadow.WorkspaceRepository', SlowRepository), \
                 patch('pilot.confluence_shadow.datetime') as clock, \
                 patch('pilot.confluence_shadow.time.monotonic', side_effect=[0, 0, 2]), \
                 patch('pilot.confluence_shadow.time.sleep'):
                clock.now.side_effect = [AT, later, later, later]
                output = run_shadow(root, model, seconds=1)
            row = json.loads((output/'observations.jsonl').read_text())
            self.assertEqual(row['reason'], 'STALE_OR_FUTURE_FRAME')
            self.assertEqual(row['at'], later.isoformat())

    def test_real_clock_follows_stat_but_explicit_replay_clock_does_not_advance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory); path = root/'orderflow'/RUN/'receipts.jsonl'
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(receipt(1))+'\n'+json.dumps(receipt(2))+'\n', newline='\n')
            repository = WorkspaceRepository(root)
            with patch.object(repository, '_workflow', side_effect=lambda value, now: value), \
                 patch('pilot.orderflow_service.datetime') as clock:
                clock.now.side_effect = [AT, AT+timedelta(seconds=1)]
                current = repository.document(RUN)
            self.assertTrue(current['source']['complete_read'])
            self.assertEqual(current['coverage']['accepted'], 2)
            replay = WorkspaceRepository(root)
            with patch.object(replay, '_workflow', side_effect=lambda value, now: value):
                earlier = replay.document(RUN, AT)
            self.assertEqual(earlier['source']['read_pending_reason'], 'future_receipt')
            self.assertEqual(earlier['coverage']['accepted'], 1)
            bounded = WorkspaceRepository(root)
            with patch.object(bounded, '_workflow', side_effect=lambda value, now: value), \
                 patch('pilot.orderflow_service.MAX_READ', 1):
                limited = bounded.document(RUN, AT+timedelta(seconds=1))
            self.assertEqual(limited['source']['read_pending_reason'], 'byte_budget')

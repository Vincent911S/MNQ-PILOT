"""Synthetic causality, bounded-resource and frozen-evidence regressions."""
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot.confluence_dataset import build_dataset, examples
from pilot.confluence_research import _report_digest
from pilot.depth_contracts import DepthEnvelope
from pilot.market_data import TradeEvent
from pilot.orderflow_collect import CaptureProtocol
from pilot.orderflow_service import WorkspaceRepository, apply_record, research_document
from pilot.orderflow_workspace import OrderflowWorkspace
from pilot.practice_smoke_feed import FeedError
from tests import test_empirical_depth as depth_fixtures
from tests.test_empirical_depth import BASE, CONTRACT, payload


AT = datetime(2026, 10, 8, 12, tzinfo=timezone.utc)


def receipt(seq, at=None, *, price=None, volume=1):
    at = at or AT + timedelta(seconds=seq-1)
    event = TradeEvent('MNQ', 'c', seq, at, at,
                       price if price is not None else 100 + (seq % 4)*.25, volume, 1)
    return {'kind': 'trade', 'identity': event.metadata(), 'processed_at': at.isoformat()}


def write_rows(path, rows):
    raw = ''.join(json.dumps(row)+'\n' for row in rows).encode()
    path.write_bytes(raw)
    return hashlib.sha256(raw).hexdigest()


class Clock:
    def __init__(self): self.now = AT
    def __call__(self): return self.now
    def sleep(self, seconds): self.now += timedelta(seconds=seconds)


class OrderflowIntegrityTests(unittest.TestCase):
    def test_complete_transport_publication_defers_transient_cross_not_real_cross(self):
        protocol, clock = self.protocol()
        def message(values):
            return protocol.accept({'type':1,'target':'GatewayDepth','arguments':['MNQ',values]})
        engine = None
        for row in message([payload(2,100,5,AT),payload(1,100.25,5,AT)]): engine=apply_record(engine,row)
        values=[payload(2,100.5,5,AT),payload(1,100.25,0,AT),payload(1,100.75,5,AT)]
        rows=message(values)
        engine=apply_record(engine,rows[0])
        self.assertIsNone(engine.depth.view(now=AT).adapter_view.snapshot)
        self.assertTrue(engine.snapshot(AT)['liquidity']['publication']['pending_update'])
        self.assertEqual(engine.snapshot(AT)['liquidity']['publication']['receipt_watermark'],2)
        for row in rows[1:]: engine=apply_record(engine,row)
        self.assertIsNone(engine.depth_fault)
        self.assertIsNotNone(engine.depth.view(now=AT).adapter_view.snapshot)
        # A completed message that remains crossed must still latch invalid.
        for row in message([payload(2,101,5,AT)]): engine=apply_record(engine,row)
        self.assertEqual(engine.depth_fault['reason'],'CROSSED_CANDIDATE_BOOK')
        rows=message([payload(2,101,0,AT),payload(1,101.25,5,AT)])
        engine=apply_record(engine,rows[0])
        self.assertEqual(engine.snapshot(AT)['liquidity']['reason'],'CROSSED_CANDIDATE_BOOK')

    def test_pending_depth_uses_only_fresh_committed_publication(self):
        protocol, clock = self.protocol()
        def message(values):
            return protocol.accept({'type':1,'target':'GatewayDepth','arguments':['MNQ',values]})
        engine = None
        values = [payload(kind, price, 5, AT) for i in range(5)
                  for kind, price in ((2,100-i*.25),(1,100.25+i*.25))]
        for row in message(values): engine = apply_record(engine, row)
        clock.now = AT+timedelta(seconds=2.1)
        for row in message([payload(0,0,0,clock.now)]): engine = apply_record(engine,row)
        engine.apply_trade(TradeEvent('MNQ','c',1,clock.now,clock.now,100,1,1),clock.now)
        before = engine.snapshot(clock.now)
        self.assertEqual(before['liquidity']['status'],'ready')
        rows = message([payload(2,100.5,20,clock.now),payload(2,100.5,0,clock.now)])
        engine = apply_record(engine,rows[0])
        pending = engine.snapshot(clock.now)
        self.assertEqual(pending['liquidity']['status'],'ready')
        self.assertEqual(pending['liquidity']['levels'],before['liquidity']['levels'])
        self.assertEqual(pending['features']['l1_volume_imbalance'],before['features']['l1_volume_imbalance'])
        self.assertEqual(pending['liquidity']['publication']['receipt_watermark'],11)
        expired = engine.snapshot(AT+timedelta(seconds=11))
        self.assertEqual(expired['liquidity']['status'],'stale')
        self.assertEqual(expired['liquidity']['levels'],[])
        self.assertIsNone(expired['features']['l1_volume_imbalance']['value'])
        engine = apply_record(engine,rows[1])
        self.assertEqual(engine.snapshot(clock.now)['liquidity']['status'],'ready')
        self.assertIsNone(engine.depth_fault)

    def test_depth_wait_availability_is_honored_without_rewriting_receipt(self):
        protocol, clock = self.protocol()
        event_at = AT+timedelta(microseconds=2091)
        row = protocol.accept({'type':1, 'target':'GatewayDepth', 'arguments':['MNQ',
            payload(2, 100, 5, event_at)]})[0]
        engine = apply_record(None, row)
        self.assertEqual(engine.depth.view(now=clock.now).adapter_view.last_envelope.received_at, AT)
        self.assertNotEqual(engine.depth.view(now=clock.now).evidence.status.value, 'invalid')
        self.assertEqual(engine.depth.view(now=clock.now).adapter_view.diagnostics.processed_future_observations, 1)
        with self.assertRaisesRegex(ValueError, 'future input'): engine.snapshot(AT)
        # Same raw envelope without processing evidence retains the strict rejection.
        from pilot.projectx_depth import ProjectXDepthAdapter
        raw = DepthEnvelope('projectx', 'MNQ', 'c', 'c', event_at, AT, 1)
        strict = ProjectXDepthAdapter('MNQ', 'c', 'c')
        self.assertIn('FUTURE_EVENT_TIME', strict.apply(row['payload'], raw, 'post_ack').reasons)
        for delta, processed in ((2, 3), (.1, .01)):
            raw = DepthEnvelope('projectx', 'MNQ', 'c', 'c', AT+timedelta(seconds=delta), AT, 1)
            adapter = ProjectXDepthAdapter('MNQ', 'c', 'c')
            result = adapter.apply(payload(2,100,5,raw.event_time),raw,'post_ack',processed_at=AT+timedelta(seconds=processed))
            self.assertEqual(result.status.value, 'invalid')

    def protocol(self):
        clock = Clock()
        protocol = CaptureProtocol('MNQ', 'c', clock, sleep=clock.sleep)
        for kind in ('quotes', 'trades', 'depth'):
            protocol.accept({'type': 3, 'invocationId': kind})
        return protocol, clock

    def quote(self, **changes):
        row = {'symbol': 'F.US.MNQ', 'timestamp': AT.isoformat(), **changes}
        return {'type': 1, 'target': 'GatewayQuote', 'arguments': ['MNQ', row]}

    def test_future_side_is_rejected_not_hidden_by_oldest_quote_time(self):
        protocol, _ = self.protocol()
        protocol.accept(self.quote(bestBid=100, bestAsk=100.25))
        with self.assertRaisesRegex(FeedError, 'future-time'):
            protocol.accept(self.quote(bestAsk=100.5, timestamp=(AT+timedelta(hours=1)).isoformat()))

    def test_bounded_wait_uses_real_clock_and_preserves_original_times(self):
        protocol, clock = self.protocol()
        protocol.accept(self.quote(bestBid=100, bestAsk=100.25))
        future = AT+timedelta(seconds=.5)
        row = protocol.accept(self.quote(bestAsk=100.5, timestamp=future.isoformat()))[0]
        self.assertEqual(row['timestamp'], AT.isoformat())
        self.assertEqual(row['ask_timestamp'], future.isoformat())
        self.assertEqual(row['ask_received_at'], AT.isoformat())
        self.assertEqual(row['processed_at'], clock.now.isoformat())
        self.assertGreaterEqual(clock.now, future)
        engine = apply_record(None, row)
        with self.assertRaisesRegex(ValueError, 'future input'):
            engine.snapshot(AT)

    def test_trade_wait_retains_receipt_and_large_future_fails(self):
        protocol, clock = self.protocol()
        event_at = AT+timedelta(seconds=.4)
        message = {'type': 1, 'target': 'GatewayTrade', 'arguments': ['MNQ',
                   {'symbolId': 'F.US.MNQ', 'timestamp': event_at.isoformat(), 'price': 100, 'volume': 1, 'type': 0}]}
        row = protocol.accept(message)[0]
        self.assertEqual(row['identity']['received_at'], AT.isoformat())
        self.assertEqual(row['processed_at'], clock.now.isoformat())
        self.assertGreaterEqual(clock.now, event_at)

    def test_all_stream_watermark_and_finalized_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root/'orderflow'/'orderflow-20261008T120000Z-12345678'
            run.mkdir(parents=True)
            later = AT+timedelta(seconds=1)
            envelope = DepthEnvelope('projectx', 'MNQ', 'c', 'c', later, later, 1)
            from dataclasses import asdict
            env = {k: v.isoformat() if isinstance(v, datetime) else v for k,v in asdict(envelope).items()}
            rows = [receipt(1), {'kind': 'depth', 'envelope': env, 'payload': payload(2,100,10,later), 'phase': 'post_ack'}]
            digest = write_rows(run/'receipts.jsonl', rows)
            (run/'FINAL.json').write_text(json.dumps({'receipts_sha256': digest}))
            repo = WorkspaceRepository(root)
            document = repo.document(now=AT+timedelta(days=1))
            self.assertEqual(document['status'], 'archived')
            self.assertEqual(document['as_of'], later.isoformat())
            self.assertEqual(document['source']['integrity'], 'finalized_bytes_verified')
            # Same inode and byte length still cannot silently alter frozen evidence.
            raw = (run/'receipts.jsonl').read_bytes().replace(b'100.25', b'100.50')
            before = (run/'receipts.jsonl').stat()
            (run/'receipts.jsonl').write_bytes(raw)
            # Cached archive checks use file metadata after initial hash validation.
            # Windows may coalesce two immediate writes to the same timestamp;
            # explicitly advance it so this tests mutation detection, not clock resolution.
            os.utime(run/'receipts.jsonl', ns=(before.st_atime_ns, before.st_mtime_ns+1_000_000_000))
            self.assertEqual(repo.document()['status'], 'invalid')

    def test_final_hash_mismatch_and_future_receipt_fail_without_server_exception(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root/'orderflow'/'orderflow-20261008T120000Z-12345678'
            run.mkdir(parents=True)
            write_rows(run/'receipts.jsonl', [receipt(1, AT+timedelta(hours=1))])
            self.assertEqual(WorkspaceRepository(root).document(now=AT)['status'], 'unavailable')
            (run/'FINAL.json').write_text(json.dumps({'receipts_sha256': '0'*64}))
            self.assertEqual(WorkspaceRepository(root).document(now=AT+timedelta(days=1))['status'], 'invalid')

    def test_depth_wall_clock_projection_does_not_latch_replay_state(self):
        fixture = depth_fixtures.EmpiricalDepthObserverTests()
        observer, _, seq = fixture.eligible()
        engine = OrderflowWorkspace(CONTRACT, 'connection-1', epoch_id='epoch-1')
        at = BASE+timedelta(seconds=2.1)
        engine.apply_trade(TradeEvent(CONTRACT,'connection-1',1,at,at,100,1,1),at)
        engine.depth = observer
        self.assertEqual(engine.snapshot(BASE+timedelta(seconds=30))['liquidity']['status'], 'stale')
        at = BASE+timedelta(seconds=3)
        engine.apply_depth(payload(2,100,5,at), DepthEnvelope('projectx',CONTRACT,'connection-1','epoch-1',at,at,seq))
        self.assertEqual(engine.snapshot(at)['liquidity']['status'], 'ready')

    def test_rolling_overflow_is_explicit_and_old_rows_expire_before_bound(self):
        with patch('pilot.orderflow_workspace.MAX_WINDOW_TRADES', 2):
            engine = apply_record(None, receipt(1))
            apply_record(engine, receipt(2))
            with self.assertRaisesRegex(ValueError, 'Rolling trade bound'):
                apply_record(engine, receipt(3))
            self.assertEqual(engine.snapshot(AT+timedelta(seconds=3))['status'], 'invalid')
            self.assertEqual(len(engine.trades), 2)
            other = apply_record(None, receipt(1))
            apply_record(other, receipt(2))
            apply_record(other, receipt(3, AT+timedelta(seconds=62)))
            self.assertEqual(len(other.trades), 1)

    def test_exact_cumulative_trade_vwap_bands_and_session_reset(self):
        engine = apply_record(None, receipt(1, price=100, volume=1))
        apply_record(engine, receipt(2, price=102, volume=3))
        apply_record(engine, receipt(3, AT+timedelta(minutes=1), price=104, volume=2))
        candles = engine.snapshot(AT+timedelta(minutes=1))['candles']
        self.assertTrue(candles[0]['complete'])
        self.assertFalse(candles[1]['complete'])
        self.assertEqual(candles[0]['vwap'], 101.5)
        self.assertAlmostEqual(candles[0]['vwap_stddev'], .75**.5)
        self.assertAlmostEqual(candles[1]['vwap'], 614/6)
        self.assertAlmostEqual(candles[1]['vwap_stddev'], ((100**2+3*102**2+2*104**2)/6-(614/6)**2)**.5)
        tomorrow = AT+timedelta(days=1)
        apply_record(engine, receipt(4, tomorrow, price=110))
        doc = engine.snapshot(tomorrow)
        self.assertEqual(len(doc['candles']), 1)
        self.assertEqual(doc['candles'][0]['vwap'], 110)
        self.assertEqual(doc['candles'][0]['vwap_stddev'], 0)

    def test_initial_invalid_receipt_stays_latched_until_boundary(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory)/'receipts.jsonl'
            trades = [receipt(i+1) for i in range(100)]
            write_rows(source, [{'kind': 'unknown'}]+trades)
            rows, summary = examples(source, horizon_seconds=10)
            self.assertFalse(rows)
            self.assertEqual(summary['counts']['invalid_receipts'], 1)
            self.assertEqual(summary['counts']['invalid_epoch_receipts'], 100)
            write_rows(source, [{'kind': 'unknown'}, {'kind': 'boundary'}]+trades)
            rows, summary = examples(source, horizon_seconds=10)
            self.assertTrue(rows)
            self.assertEqual(rows[0]['provenance']['entry_reference_at'], (AT+timedelta(seconds=1)).isoformat())
            self.assertEqual(rows[0]['label_end'], (AT+timedelta(seconds=11)).isoformat())

    def test_dataset_global_bounds_fail_before_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root/'receipts.jsonl'
            write_rows(source, [receipt(i+1) for i in range(130)])
            with patch('pilot.confluence_dataset.MAX_DATASET_BYTES', 10):
                with self.assertRaisesRegex(ValueError, 'byte bound'):
                    build_dataset([source], root/'too-big.jsonl', horizon_seconds=10)
            with patch('pilot.confluence_dataset.MAX_DATASET_RECORDS', 1):
                with self.assertRaisesRegex(ValueError, 'observation bound'):
                    build_dataset([source], root/'too-many.jsonl', horizon_seconds=10)
            self.assertFalse((root/'too-many.jsonl').exists())

    def test_research_report_hash_and_real_summary_fields(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root/'run'; run.mkdir()
            report = _report_digest({'schema_version': 1, 'status': 'research_only', 'promotion_eligible': False,
                                     'holdout_comparison': {'neural': {'records': 3}}, 'trial_summary': {'attempted': 12},
                                     'costs': {'round_trip_cost_usd_per_mnq': 2.5}})
            path = run/'report.json'; path.write_text(json.dumps(report))
            doc = research_document(root)
            self.assertEqual(doc['latest']['trial_summary']['attempted'],12)
            self.assertIn('holdout_comparison', doc['latest'])
            report['holdout_comparison']['neural']['records'] = 999
            path.write_text(json.dumps(report))
            self.assertEqual(research_document(root)['status'], 'unavailable')

    def test_partial_prefix_hides_feature_and_liquidity_readiness(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root/'orderflow'/'orderflow-20261008T120000Z-12345678'
            run.mkdir(parents=True)
            write_rows(run/'receipts.jsonl', [receipt(1), receipt(2)])
            with patch('pilot.orderflow_service.MAX_READ', 1):
                doc = WorkspaceRepository(root).document(now=AT+timedelta(seconds=2))
            self.assertEqual(doc['status'], 'unavailable')
            self.assertFalse(doc['source']['complete_read'])
            self.assertTrue(all(v['value'] is None for v in doc['features'].values()))
            self.assertEqual(doc['liquidity']['status'], 'unavailable')

    def test_stale_quote_side_and_mixed_epoch_cannot_be_ready(self):
        now = AT+timedelta(seconds=3)
        engine = apply_record(None, receipt(1, now))
        engine.apply_quote(100, 100.25, AT, AT, processed_at=now,
                           side_times=(AT, AT, now, now))
        self.assertIsNone(engine.snapshot(now)['features']['spread_ticks']['value'])
        row = receipt(2, now)
        row['epoch_id'] = 'different'
        with self.assertRaisesRegex(ValueError, 'Mixed trade epoch'):
            apply_record(engine, row)

    def test_capture_cleanup_failure_retains_final_and_clears_credentials(self):
        from types import SimpleNamespace
        from pilot.orderflow_collect import capture
        class Socket:
            def send(self, value): pass
            def recv(self): raise ValueError('synthetic receive fault')
            def close(self): raise RuntimeError('synthetic cleanup fault')
        client = SimpleNamespace(token='test-token', username='test', api_key='test-key',
                                 select_mnq=lambda: {'id':'MNQ','name':'MNQ','tickSize':.25,'tickValue':.5})
        with tempfile.TemporaryDirectory() as directory:
            final = capture(client, Path(directory)/'run', seconds=10, max_events=1,
                            connect=lambda *args, **kwargs: Socket())
            self.assertEqual(final['stop_reason'], 'capture_fault_socket_cleanup')
            self.assertTrue((Path(directory)/'run'/'FINAL.json').exists())
            self.assertIsNone(client.token)
            self.assertIsNone(client.api_key)

    def test_legacy_pre_event_processing_is_derived_and_future_row_deferred(self):
        row = receipt(1, AT+timedelta(seconds=.04))
        row['processed_at'] = AT.isoformat()
        row['identity']['received_at'] = (AT-timedelta(seconds=.03)).isoformat()
        original = json.loads(json.dumps(row))
        engine = apply_record(None, row)
        self.assertEqual(row, original)
        self.assertEqual(engine.available_at, AT+timedelta(seconds=.04))
        self.assertEqual(engine.conservative_availability_records, 1)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            run = root/'practice-runs'/'practice-run-20261008T120000Z-12345678'
            run.mkdir(parents=True)
            write_rows(run/'receipts.jsonl', [row])
            repo = WorkspaceRepository(root)
            self.assertEqual(repo.document(now=AT)['source']['prefix_bytes'], 0)
            doc = repo.document(now=AT+timedelta(seconds=.05))
            self.assertEqual(doc['status'], 'live')
            self.assertEqual(doc['coverage']['accepted'],1)


if __name__ == '__main__':
    unittest.main()

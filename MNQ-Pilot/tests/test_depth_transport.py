from dataclasses import asdict
from datetime import datetime, timezone, timedelta
import unittest
import json
import hashlib
import tempfile
from pathlib import Path

from pilot.depth_contracts import DepthEnvelope
from pilot.depth_transport import DepthTransport, BASIS
from pilot.orderflow_service import apply_record, WorkspaceRepository
from pilot.confluence_dataset import examples
from pilot.market_data import TradeEvent

AT = datetime(2026, 10, 8, 19, tzinfo=timezone.utc)


def row(seq, kind=2, price=100, quantity=2, batch=None, at=AT):
    env = DepthEnvelope('projectx', 'MNQ', 'c', 'c', at, at, seq)
    value = {'kind': 'depth', 'envelope': {k: v.isoformat() if isinstance(v, datetime) else v
             for k, v in asdict(env).items()}, 'phase': 'post_ack', 'processed_at': at.isoformat(),
             'payload': {'type': kind, 'price': price, 'volume': quantity,
                         'currentVolume': 0, 'timestamp': at.isoformat()}}
    if batch is not None:
        value['transport_batch'] = batch
    return value


def group(index, count=2, message=1):
    return {'schema_version': 1, 'local_message_id': message, 'index': index,
            'count': count, 'basis': BASIS}


class DepthTransportTests(unittest.TestCase):
    def test_live_prefix_hides_incomplete_group_and_replay_matches(self):
        rows = [row(1, batch=group(0)), row(2, 1, 100.25, batch=group(1))]
        engine = apply_record(None, rows[0])
        self.assertEqual(engine.snapshot(AT)['liquidity']['reason'], 'DEPTH_TRANSPORT_GROUP_INCOMPLETE')
        self.assertEqual(engine.snapshot(AT)['liquidity']['levels'], [])
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            engine.depth_transport.require_complete()
        engine = apply_record(engine, rows[1])
        replay = None
        for item in rows:
            replay = apply_record(replay, item)
        self.assertEqual(engine.snapshot(AT), replay.snapshot(AT))
        engine.depth_transport.require_complete()
        self.assertEqual(engine.depth_transport.summary()['completed_groups'], 1)
        self.assertFalse(engine.depth_transport.summary()['exchange_atomicity_verified'])

    def test_gap_after_locked_book_is_not_hidden_by_latched_observer(self):
        engine = apply_record(None, row(1))
        engine = apply_record(engine, row(2, 1, 100))
        self.assertIn('LOCKED_OBSERVED_BOOK', engine.depth_fault['reason'])
        with self.assertRaisesRegex(ValueError, 'DISCONTINUITY'):
            apply_record(engine, row(4, 2, 100, 0))
        self.assertTrue(engine.invalid)

    def test_transport_fault_is_visible_even_without_a_prior_book_fault(self):
        engine = apply_record(None, row(1))
        engine = apply_record(engine, row(2, 1, 100.25))
        with self.assertRaisesRegex(ValueError, 'DISCONTINUITY'):
            apply_record(engine, row(4))
        state = engine.snapshot(AT)['liquidity']
        self.assertEqual(state['status'], 'invalid')
        self.assertEqual(state['reason'], 'DEPTH_RECEIPT_DISCONTINUITY')
        self.assertEqual(state['first_fault']['receipt_sequence'], 4)
        self.assertTrue(state['recovery']['required'])

    def test_level_repair_preserves_fault_and_requests_fresh_connection(self):
        engine = apply_record(None, row(1))
        engine = apply_record(engine, row(2, 1, 100))
        engine = apply_record(engine, row(3, 2, 100, 0))
        state = engine.snapshot(AT)['liquidity']
        self.assertEqual(state['status'], 'invalid')
        self.assertEqual(state['first_fault']['receipt_sequence'], 2)
        self.assertTrue(state['recovery']['required'])
        self.assertFalse(state['recovery']['automatic_recovery'])
        self.assertEqual(state['levels'], [])

    def test_group_order_identity_and_size_changes_rejected(self):
        for bad in (group(0), group(1, 3), group(1, message=2), group(True), group(1, count=10001)):
            with self.subTest(bad=bad):
                engine = apply_record(None, row(1, batch=group(0)))
                with self.assertRaises(ValueError):
                    apply_record(engine, row(2, 1, 100.25, batch=bad))

    def test_partial_group_cannot_be_interleaved_or_downgraded(self):
        engine = apply_record(None, row(1, batch=group(0)))
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            apply_record(engine, {'kind': 'quote'})
        with self.assertRaisesRegex(ValueError, 'PROVENANCE_CHANGED'):
            apply_record(engine, row(2))

    def test_direct_trade_and_quote_calls_cannot_interleave_pending_group(self):
        engine = apply_record(None, row(1, batch=group(0)))
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            engine.apply_trade(TradeEvent('MNQ', 'c', 1, AT, AT, 100, 1, 1), AT)
        with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
            engine.apply_quote(100, 100.25, AT, AT)

    def test_calendar_rollover_does_not_recover_faulted_depth(self):
        engine = apply_record(None, row(1))
        engine = apply_record(engine, row(2, 1, 100))
        engine.apply_trade(TradeEvent('MNQ', 'c', 1, AT, AT, 100, 1, 1), AT)
        tomorrow = AT + timedelta(days=1)
        engine.apply_trade(TradeEvent('MNQ', 'c', 2, tomorrow, tomorrow, 100, 1, 1), tomorrow)
        state = engine.snapshot(tomorrow)['liquidity']
        self.assertEqual(state['status'], 'invalid')
        self.assertTrue(state['recovery']['required'])
        self.assertEqual(state['first_fault']['receipt_sequence'], 2)

    def test_completed_group_cannot_be_reused(self):
        engine = apply_record(None, row(1, batch=group(0, 1)))
        with self.assertRaisesRegex(ValueError, 'DISCONTINUITY'):
            apply_record(engine, row(2, batch=group(0, 1)))

    def test_legacy_capture_does_not_infer_groups_from_shared_timestamp(self):
        engine = apply_record(None, row(1))
        engine = apply_record(engine, row(2, 1, 100.25))
        self.assertEqual(engine.depth_transport.summary()['status'], 'unavailable')
        self.assertEqual(engine.depth_transport.summary()['completed_groups'], 0)

    def test_receipt_clock_and_ack_regressions_rejected(self):
        for change in ('clock', 'phase', 'provider'):
            engine = apply_record(None, row(1))
            second = row(2, at=AT-timedelta(seconds=1) if change=='clock' else AT)
            if change == 'phase': second['phase'] = 'pre_ack'
            if change == 'provider': second['envelope']['provider'] = 'other'
            with self.subTest(change=change), self.assertRaises(ValueError):
                apply_record(engine, second)

    def test_finalized_partial_group_is_rejected_by_archive_and_dataset(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root/'orderflow'/'orderflow-20261008T190000Z-abcdef12'
            folder.mkdir(parents=True)
            raw = (json.dumps(row(1, batch=group(0)))+'\n').encode()
            source = folder/'receipts.jsonl'
            source.write_bytes(raw)
            (folder/'FINAL.json').write_text(json.dumps({'receipts_sha256':hashlib.sha256(raw).hexdigest()}))
            document = WorkspaceRepository(root).document(folder.name, now=AT)
            self.assertEqual(document['status'], 'invalid')
            with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
                examples(source)
            source.write_bytes(raw + b'{"kind":"boundary"}\n')
            with self.assertRaisesRegex(ValueError, 'INCOMPLETE'):
                examples(source)


if __name__ == '__main__':
    unittest.main()

"""Local GatewayDepth transport grouping does not claim exchange atomicity."""
from datetime import datetime, timezone
import unittest

from pilot.orderflow_collect import CaptureProtocol


AT = datetime(2026, 10, 8, 12, tzinfo=timezone.utc)


def depth(price):
    return {'timestamp': AT.isoformat(), 'type': 1, 'price': price,
            'volume': 4, 'currentVolume': 3}


def gateway(payload):
    return {'type': 1, 'target': 'GatewayDepth', 'arguments': ['MNQ', payload]}


class TransportBatchTests(unittest.TestCase):
    def test_singleton_and_array_keep_distinct_local_message_groups(self):
        protocol = CaptureProtocol('MNQ', 'connection', lambda: AT)
        singleton = protocol.accept(gateway(depth(100)))[0]
        protocol.accept({'type': 3, 'invocationId': 'depth'})
        pair = protocol.accept(gateway([depth(100.25), depth(100.5)]))
        next_singleton = protocol.accept(gateway(depth(100.75)))[0]
        receipts = [singleton, *pair, next_singleton]
        self.assertEqual([row['transport_batch']['local_message_id'] for row in receipts], [1, 2, 2, 3])
        self.assertEqual([row['transport_batch']['index'] for row in receipts], [0, 0, 1, 0])
        self.assertEqual([row['transport_batch']['count'] for row in receipts], [1, 2, 2, 1])
        self.assertEqual([row['envelope']['receipt_sequence'] for row in receipts], [1, 2, 3, 4])
        self.assertEqual([row['envelope']['provider_sequence'] for row in receipts], [None] * 4)
        self.assertEqual([row['payload']['price'] for row in receipts], [100, 100.25, 100.5, 100.75])
        self.assertEqual([row['phase'] for row in receipts], ['pre_ack', 'post_ack', 'post_ack', 'post_ack'])
        self.assertEqual([row['envelope']['received_at'] for row in receipts], [AT.isoformat()] * 4)
        self.assertEqual([row['processed_at'] for row in receipts], [AT.isoformat()] * 4)
        for row in receipts:
            batch = row['transport_batch']
            self.assertEqual(batch['schema_version'], 1)
            self.assertEqual(batch['basis'], 'local_transport_group_not_exchange_atomicity')
            self.assertEqual(set(batch), {'schema_version', 'local_message_id', 'index', 'count', 'basis'})
            self.assertNotIn('exchange_sequence', row)


if __name__ == '__main__':
    unittest.main()

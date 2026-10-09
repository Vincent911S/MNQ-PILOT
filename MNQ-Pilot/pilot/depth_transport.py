"""Local depth receipt/group integrity, independent of book readiness.

Message groups are transport provenance, never exchange atomicity. Validation
continues after a book fault; an invalid book must not hide later receipt gaps.
"""
from dataclasses import dataclass
from datetime import datetime


BASIS = 'local_transport_group_not_exchange_atomicity'


@dataclass
class DepthTransport:
    last_sequence: int | None = None
    last_received: datetime | None = None
    post_ack_seen: bool = False
    grouped: bool | None = None
    last_message: int = 0
    pending: tuple | None = None
    next_index: int = 0
    completed_groups: int = 0

    def accept(self, envelope, phase, batch=None):
        if envelope.provider != 'projectx':
            raise ValueError('DEPTH_PROVIDER_MISMATCH')
        if self.last_sequence is not None and envelope.receipt_sequence != self.last_sequence + 1:
            raise ValueError('DEPTH_RECEIPT_DISCONTINUITY')
        if self.last_received is not None and envelope.received_at < self.last_received:
            raise ValueError('DEPTH_RECEIPT_TIME_REGRESSION')
        if phase not in ('pre_ack', 'post_ack') or (self.post_ack_seen and phase != 'post_ack'):
            raise ValueError('DEPTH_PHASE_REGRESSION')
        grouped = batch is not None
        if self.grouped is not None and grouped != self.grouped:
            raise ValueError('DEPTH_TRANSPORT_PROVENANCE_CHANGED')
        if grouped:
            if (not isinstance(batch, dict) or type(batch.get('schema_version')) is not int
                    or batch['schema_version'] != 1 or batch.get('basis') != BASIS
                    or any(type(batch.get(k)) is not int for k in ('local_message_id', 'index', 'count'))
                    or not 1 <= batch['count'] <= 10000 or not 0 <= batch['index'] < batch['count']):
                raise ValueError('DEPTH_TRANSPORT_METADATA_INVALID')
            identity = (batch['local_message_id'], batch['count'], envelope.received_at, phase)
            if self.pending is None:
                if batch['index'] != 0 or batch['local_message_id'] != self.last_message + 1:
                    raise ValueError('DEPTH_TRANSPORT_GROUP_DISCONTINUITY')
                self.pending, self.next_index = identity, 0
            if identity != self.pending or batch['index'] != self.next_index:
                raise ValueError('DEPTH_TRANSPORT_GROUP_DISCONTINUITY')
            self.next_index += 1
            if self.next_index == batch['count']:
                self.last_message = batch['local_message_id']
                self.completed_groups += 1
                self.pending, self.next_index = None, 0
        self.grouped = grouped
        self.last_sequence, self.last_received = envelope.receipt_sequence, envelope.received_at
        self.post_ack_seen |= phase == 'post_ack'

    def require_complete(self):
        if self.pending is not None:
            raise ValueError('DEPTH_TRANSPORT_GROUP_INCOMPLETE')

    def summary(self):
        return {'schema_version': 1, 'basis': BASIS,
                'status': 'pending' if self.pending else 'recorded' if self.grouped else 'unavailable',
                'completed_groups': self.completed_groups,
                'pending_elements': self.pending[1] - self.next_index if self.pending else 0,
                'last_receipt_sequence': self.last_sequence,
                'exchange_atomicity_verified': False}

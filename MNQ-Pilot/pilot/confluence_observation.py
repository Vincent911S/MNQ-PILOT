"""Versioned causal receipt sampling, shared by dataset and forward shadow.

Polling may delay delivery, never move the selected receipt. An observed silence
is an availability veto for the entire epoch, not proof of exchange data loss.
"""
import hashlib
import json
from .domain import trading_day

POLICY = 'first-trade-receipt-per-minute-contiguous-epoch-v2'
LEGACY_DATASET_POLICY = 'first-trade-receipt-per-minute-exploratory-v1'
LEGACY_SHADOW_POLICY = 'first-available-poll-per-minute-v1'


def digest(value):
    return hashlib.sha256(json.dumps(value, allow_nan=False, sort_keys=True,
                                    separators=(',', ':')).encode()).hexdigest()


class ReceiptSampler:
    """Single-writer, constant sampling state; caller retains emitted evidence."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.last_minute = None

    def capture(self, engine, record):
        if record.get('kind', 'trade') != 'trade' or engine is None or engine.last is None:
            return None
        event = engine.last
        key = (event.contract_id, event.connection_id, engine.epoch_id,
               event.timestamp.replace(second=0, microsecond=0))
        if key == self.last_minute:
            return None
        self.last_minute = key  # A rejected first receipt is never replaced later.
        document = engine.snapshot(engine.available_at)
        compact = {name: document[name] for name in
                   ('version', 'status', 'as_of', 'source', 'coverage', 'features')}
        compact['observation_policy'] = POLICY
        compact['source'].update(receipt_id=event.metadata()['event_id'], epoch_id=engine.epoch_id)
        compact['sample_reason'] = ('LIVE_VERSIONED_FRAME_REQUIRED' if document['status'] != 'live'
                                    else 'INCOMPLETE_RECEIPT_COVERAGE'
                                    if document['coverage']['contiguous'] is not True else None)
        if compact['sample_reason'] is None:
            if trading_day(engine.available_at) != trading_day(event.timestamp):
                compact['sample_reason'] = 'CROSS_SESSION_AVAILABILITY'
            elif not 0 <= (engine.available_at-event.timestamp).total_seconds() <= 2:
                compact['sample_reason'] = 'STALE_OR_FUTURE_FRAME'
        # Bind the causal feature/availability identity, independent of delivery.
        compact['sample_sha256'] = digest(compact)
        return compact

"""Build immutable, receipt-aware research examples from recorded market streams.

Labels are future trade-price markouts, not executable fills. Entry reference is
the first subsequent print at/after feature availability. Costs are applied by
the research evaluator; no account P&L is inferred here.
"""
import argparse
from collections import Counter
from datetime import timedelta
import hashlib
import json
from pathlib import Path

from .domain import stamp, trading_day
from .orderflow_service import apply_record, typed_trade, MAX_LINE, MAX_FILE
from .orderflow_workspace import VERSION
from .confluence_observation import POLICY, ReceiptSampler
from .research_receipts import research_receipt, source_limit
from .receipt_stream import ReceiptFile


# Raw receipts stream one source at a time; derived examples have a separate budget.
MAX_CORPUS_BYTES = 8 * 1024 * 1024 * 1024
MAX_DATASET_BYTES = 512 * 1024 * 1024
MAX_DATASET_RECORDS = 500_000


FEATURES = ('observed_vwap_distance', 'classified_delta', 'classification_coverage',
            'delta_ratio_60s', 'trade_intensity_60s', 'volume_velocity_60s',
            'price_change_60s', 'observed_atr_14', 'poc_distance', 'value_area_location',
            'candle_body_ratio', 'range_points', 'spread_ticks', 'l1_volume_imbalance',
            'weighted_mid_points', 'observed_n_level_imbalance', 'gamma_exposure')


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(',', ':'))


def examples(path, *, horizon_seconds=60, max_records=MAX_DATASET_RECORDS, max_bytes=None):
    max_bytes = MAX_DATASET_BYTES if max_bytes is None else max_bytes
    if type(max_records) is not int or max_records < 0 or type(max_bytes) is not int or max_bytes < 0:
        raise ValueError('Invalid remaining dataset budget')
    retained_bytes = 0
    path = research_receipt(path)
    limit = source_limit(path) if isinstance(path,ReceiptFile) else MAX_FILE
    if path.stat().st_size > limit:
        raise ValueError('Input exceeds research bound')
    if type(horizon_seconds) is not int or not 10 <= horizon_seconds <= 600:
        raise ValueError('Horizon must be 10..600 seconds')
    engine = None
    invalid_epoch = False
    consumed_bytes = 0
    pending = []
    rows = []
    counts = Counter()
    source_hash = hashlib.sha256()
    sampler = ReceiptSampler()
    rejections = []
    with path.open('rb') as handle:
        while True:
            raw = handle.readline(MAX_LINE+1)
            if not raw:
                break
            if len(raw) > MAX_LINE or not raw.endswith(b'\n'):
                raise ValueError('Oversized or incomplete research receipt')
            consumed_bytes += len(raw)
            if consumed_bytes > limit:
                raise ValueError('Input exceeds total research byte bound')
            source_hash.update(raw)
            record = json.loads(raw)
            counts['receipts'] += 1
            if isinstance(record, dict) and record.get('kind') == 'boundary':
                if engine:
                    engine.depth_transport.require_complete()
                counts['censored_boundary'] += len(pending)
                pending, engine = [], None
                sampler.reset()
                invalid_epoch = False
                continue
            if invalid_epoch:
                counts['invalid_epoch_receipts'] += 1
                continue
            prior = engine.last if engine else None
            try:
                engine = apply_record(engine, record)
            except (ValueError, TypeError, KeyError, OverflowError):
                invalid_epoch = True
                counts['invalid_receipts'] += 1
                counts['censored_invalid'] += len(pending)
                pending = []
                # Preserve an invalid epoch until an explicit boundary. No
                # silently repairing a bad connection by sorting or renumbering.
                if engine:
                    engine.invalidate('INVALID_DATASET_RECEIPT')
                continue
            if record.get('kind', 'trade') != 'trade' or not engine or not engine.last:
                continue
            event = engine.last
            if engine.invalid:
                counts['invalid_epoch_trades'] += 1
                continue
            at = engine.available_at
            if prior and (trading_day(prior.timestamp) != trading_day(event.timestamp) or
                          (event.timestamp-prior.timestamp).total_seconds() > 10):
                counts['censored_gap_or_session'] += len(pending)
                pending = []
            remaining = []
            for example in pending:
                observed = stamp(example['available_at'])
                if 'entry_reference_price' not in example:
                    if at > observed+timedelta(seconds=2):
                        counts['censored_entry_latency'] += 1
                        continue
                    if event.timestamp < observed:
                        remaining.append(example); continue
                    example['entry_reference_price'] = event.price
                    example['entry_reference_at'] = at.isoformat()
                    remaining.append(example); continue
                entry_at = stamp(example['entry_reference_at'])
                target_at = entry_at+timedelta(seconds=horizon_seconds)
                if at > target_at+timedelta(seconds=2):
                    counts['censored_label_latency'] += 1
                    continue
                if event.timestamp < target_at:
                    remaining.append(example); continue
                entry_price = example.pop('entry_reference_price')
                reference_at = example.pop('entry_reference_at')
                example.update(label_end=at.isoformat(), target=event.price-entry_price)
                example['provenance'].update(entry_reference_at=reference_at,
                                            entry_reference_price=entry_price,
                                            exit_reference_price=event.price,
                                            label_receipt_id=event.metadata()['event_id'])
                if len(rows)+len(rejections) >= max_records:
                    raise ValueError('Dataset observation bound exceeded')
                retained_bytes += len((canonical(example)+'\n').encode())
                if retained_bytes > max_bytes:
                    raise ValueError('Dataset retained evidence byte bound exceeded')
                rows.append(example)
            pending = remaining
            document = sampler.capture(engine, record)
            if document is None:
                continue
            if document['sample_reason']:
                counts['rejected_'+document['sample_reason']] += 1
                if len(rows)+len(rejections) >= max_records:
                    raise ValueError('Dataset rejected observation bound exceeded')
                rejection = {'receipt_id': document['source']['receipt_id'],
                                   'available_at': document['as_of'],
                                   'reason': document['sample_reason'],
                                   'sample_sha256': document['sample_sha256']}
                retained_bytes += len((canonical(rejection)+'\n').encode())
                if retained_bytes > max_bytes:
                    raise ValueError('Dataset retained evidence byte bound exceeded')
                rejections.append(rejection)
                continue
            features = {name: document['features'].get(name, {}).get('value')
                        if document['features'].get(name, {}).get('status') == 'ready' else None for name in FEATURES}
            pending.append({'record_type': 'observation', 'contract_id': event.contract_id,
                'connection_id': event.connection_id, 'timestamp': event.timestamp.isoformat(),
                'available_at': at.isoformat(), 'features': features,
                'provenance': {'feature_version': VERSION, 'observation_policy': POLICY,
                               'sample_sha256': document['sample_sha256'], 'receipt_id': event.metadata()['event_id'],
                               'horizon_seconds': horizon_seconds,
                               'availability_basis': document['source']['availability_basis'],
                               'original_processed_at': record.get('processed_at'), 'basis': 'first_subsequent_trade_markout_not_fill',
                               'entry_latency_limit_seconds': 2, 'label_latency_limit_seconds': 2,
                               'exchange_continuity_verified': False, 'historically_exposed': True}})
    if engine:
        engine.depth_transport.require_complete()
    counts['censored_end'] += len(pending)
    counts['examples'] = len(rows)
    return rows, {'receipt_sha256': source_hash.hexdigest(), 'bytes': consumed_bytes, 'counts': dict(counts),
                  'observation_policy': POLICY, 'rejected_observations': rejections}


def build_dataset(paths, output, *, horizon_seconds=60):
    paths = [Path(p).resolve() for p in paths]
    if not 1 <= len(paths) <= 100 or len(set(paths)) != len(paths):
        raise ValueError('Require 1..100 unique source files')
    if sum(research_receipt(path).stat().st_size for path in paths) > MAX_CORPUS_BYTES:
        raise ValueError('Combined inputs exceed research byte bound')
    all_rows, sources = [], []
    total_bytes = 0
    rejected_count = 0
    retained_bytes = 0
    seen_sources, seen_receipts = set(), set()
    for path in paths:
        rows, source = examples(path, horizon_seconds=horizon_seconds,
                                max_records=MAX_DATASET_RECORDS-len(all_rows)-rejected_count,
                                max_bytes=MAX_DATASET_BYTES-retained_bytes)
        retained_bytes += sum(len((canonical(row)+'\n').encode()) for row in rows)
        retained_bytes += len((canonical(source)+'\n').encode())
        if retained_bytes > MAX_DATASET_BYTES:
            raise ValueError('Dataset retained evidence byte bound exceeded')
        rejected_count += len(source['rejected_observations'])
        if rejected_count+len(all_rows)+len(rows) > MAX_DATASET_RECORDS:
            raise ValueError('Dataset accepted/rejected observation bound exceeded')
        total_bytes += source['bytes']
        if total_bytes > MAX_CORPUS_BYTES:
            raise ValueError('Combined inputs exceed research byte bound')
        if source['receipt_sha256'] in seen_sources:
            raise ValueError('Duplicate source cannot create independent evidence')
        seen_sources.add(source['receipt_sha256'])
        for row in rows:
            identity = (row['contract_id'], row['connection_id'], row['provenance']['receipt_id'])
            if identity in seen_receipts:
                raise ValueError('Overlapping source observations')
            seen_receipts.add(identity)
        all_rows.extend(rows)
        sources.append(source)
    all_rows.sort(key=lambda row: (stamp(row['available_at']), stamp(row['timestamp'])))
    checksum = hashlib.sha256()
    encoded_bytes = 0
    for row in all_rows:
        raw = (canonical(row)+'\n').encode()
        encoded_bytes += len(raw)
        if encoded_bytes > MAX_DATASET_BYTES:
            raise ValueError('Encoded dataset exceeds research byte bound')
        checksum.update(raw)
    digest = checksum.hexdigest()
    meta = {'record_type': 'metadata', 'schema_version': 1, 'dataset_sha256': digest,
            'source_status': 'exploratory', 'source': {'feature_version': VERSION, 'observation_policy': POLICY,
            'files': sources, 'examples': len(all_rows), 'horizon_seconds': horizon_seconds,
            'label_basis': 'future_trade_markout_not_execution', 'historically_exposed': True}}
    output = Path(output)
    metadata_line = (canonical(meta)+'\n').encode()
    if encoded_bytes+len(metadata_line) > MAX_DATASET_BYTES:
        raise ValueError('Encoded dataset and rejection evidence exceed research byte bound')
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open('xb') as handle:
        handle.write(metadata_line)
        for row in all_rows:
            handle.write((canonical(row)+'\n').encode())
    return meta


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, nargs='+', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--horizon-seconds', type=int, default=60)
    args = parser.parse_args()
    result = build_dataset(args.input, args.output, horizon_seconds=args.horizon_seconds)
    print('Research examples:', result['source']['examples'], '; status: exploratory; no orders')


if __name__ == '__main__':
    main()

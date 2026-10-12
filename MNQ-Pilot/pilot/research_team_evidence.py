"""Frozen, post-run research packets shared by the analyst team and dashboard."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics

from .learned_data import load_dataset, sha256_file, utc, _pairs


def read_json(path, limit=8*1024*1024):
    path = Path(path)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Linked research evidence')
    with path.open('rb') as handle:
        raw = handle.read(limit+1)
    if len(raw) > limit:
        raise ValueError('Research evidence size bound')
    def bad_constant(value):
        raise ValueError('Nonfinite research JSON')
    return json.loads(raw, object_pairs_hook=_pairs, parse_constant=bad_constant), hashlib.sha256(raw).hexdigest()


def checked_number(value):
    if type(value) not in (float, int) or not math.isfinite(value):
        raise ValueError('Invalid evidence number')
    return value


def build_packet(candles, kronos, nautilus, *, root=None, now=None):
    """Explicit cohort only. All outcomes are post-run context, never past signals."""
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        raise ValueError('Review time must be timezone-aware')
    candles, kronos, nautilus = Path(candles), Path(kronos), Path(nautilus)
    source_hashes = {}
    def take(path):
        value, digest = read_json(path)
        source_hashes[str(path.resolve())] = digest
        return value, digest
    data_hash = sha256_file(candles)
    data = load_dataset(candles)
    source_hashes[str(candles.resolve())] = data_hash
    if utc(data['bars'][-1]['available_at']) > now:
        raise ValueError('Candle evidence is not available at review time')
    if (kronos/'FAILED.json').exists():
        raise ValueError('Failed Kronos run is not a completed benchmark')
    report, _ = take(kronos/'report.json')
    plan, plan_hash = take(kronos/'plan.json')
    predictions, prediction_hash = take(kronos/'predictions.json')
    backend, backend_hash = take(kronos/'backend.json')
    if (plan.get('schema_version') != 1
            or plan.get('method') != 'kronos-frozen-causal-candle-close-v1'
            or report.get('status') != 'exploratory_complete'
            or report.get('plan_sha256') != plan_hash
            or report.get('predictions_sha256') != prediction_hash
            or report.get('backend_sha256') != backend_hash
            or plan.get('input_sha256') != data_hash
            or plan.get('contract_id') != data['contract_id']
            or plan.get('execution_authorized') is not False
            or report.get('promotion_eligible') is not False):
        raise ValueError('Kronos evidence binding mismatch')
    rows = predictions['predictions']
    if not rows or len(rows) != report['windows'] or len(rows) > 256:
        raise ValueError('Kronos window count mismatch')
    metrics = {}
    for name, key in [('kronos', 'predicted_close'), ('persistence', 'persistence_close'), ('linear_drift', 'linear_drift_close')]:
        actual = statistics.mean(abs(checked_number(r[key])-checked_number(r['actual_close'])) for r in rows)
        if abs(actual-checked_number(report['metrics'][name]['close_mae_points'])) > 1e-9:
            raise ValueError('Kronos metric does not match retained predictions')
        metrics[name] = actual
    if any(utc(r['label_available_at']) > now for r in rows):
        raise ValueError('Forecast outcome not available at review time')
    status, _ = take(nautilus/'status.json')
    manifest, manifest_hash = take(nautilus/'manifest.json')
    result, result_hash = take(nautilus/'result.json')
    if (manifest.get('schema_version') != 1
            or manifest.get('policy_version') != 'fixed-one-round-trip-v1'
            or manifest.get('scope') != 'offline_research_only'
            or status.get('status') != 'completed' or status.get('manifest_sha256') != manifest_hash
            or status.get('result_sha256') != result_hash or status.get('input_sha256') != data_hash
            or manifest.get('input_sha256') != data_hash or manifest.get('source_contract_id') != data['contract_id']
            or manifest.get('execution_approved') is not False or manifest.get('promotion_approved') is not False):
        raise ValueError('Nautilus evidence binding mismatch')
    fills = result['policy']['fill_events']
    net = None
    if result['position_state'] == 'flat_verified_by_cache' and len(fills) == 2:
        if [r['side'] for r in fills] != ['BUY', 'SELL'] or any(float(r['quantity']) != 1 for r in fills):
            raise ValueError('Unexpected prototype fill shape')
        net = (checked_number(float(fills[1]['price']))-checked_number(float(fills[0]['price'])))*2
        net -= 2*checked_number(float(manifest['config']['commission_per_side_usd']))
    news = {'status': 'unavailable', 'documents': []}
    if root is not None:
        from .research_supervisor import supervision_document
        existing = supervision_document(root, now)
        for doc in existing.get('news', {}).get('documents', [])[:5]:
            available = doc.get('available_at') or doc.get('first_received_at')
            if available and utc(available) <= now:
                news['documents'].append({k: doc[k] for k in
                    ('evidence_id', 'source_id', 'title', 'summary', 'available_at') if k in doc})
        if news['documents']:
            news['status'] = 'historical_context_not_live_news'
    packet = {'schema_version': 1, 'scope': 'post_run_research',
        'review_at': now.isoformat(), 'contract_id': data['contract_id'],
        'source_status': data['source_status'], 'controls_trading': False,
        'candles': {'count': len(data['bars']), 'start': data['bars'][0]['timestamp'],
                    'end': data['bars'][-1]['timestamp'], 'availability_basis': data['source']['availability_basis']},
        'kronos': {'windows': len(rows), 'mae_points': metrics['kronos'],
            'persistence_mae_points': metrics['persistence'], 'drift_mae_points': metrics['linear_drift'],
            'model': backend['name'], 'pretraining_overlap': backend.get('pretraining_overlap', 'unknown'),
            'weights_updated': False},
        'nautilus': {'position_state': result['position_state'], 'fill_count': len(fills),
            'simulated_net_usd': net, 'policy': manifest['policy_version'],
            'basis': 'fixed_round_trip_plumbing_not_Kronos_strategy'},
        'news': news,
        'evidence_ids': ['candles', 'kronos', 'nautilus', 'news'],
        'limitations': ['Post-run review, not a live signal or historical decision backtest.',
            'Forecast quality and simulated policy P&L measure different things.',
            'No calibrated probability, strategy alpha, institutional identity or promotion.',
            'Incomplete session samples; broader independent evaluation still required.'],
        'source_hashes': source_hashes}
    revalidate(packet)
    return packet


def revalidate(packet):
    for path, digest in packet['source_hashes'].items():
        if Path(path).is_symlink() or sha256_file(path) != digest:
            raise ValueError('Research source changed after packet preparation')


def public_packet(packet):
    """Hide machine paths from both model prompts and the dashboard."""
    return {**packet, 'source_hashes': {Path(path).parent.name+'/'+Path(path).name: value
                                      for path, value in packet['source_hashes'].items()}}

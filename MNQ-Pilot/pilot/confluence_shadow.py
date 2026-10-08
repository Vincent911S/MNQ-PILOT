"""Frozen neural observations for the desk; never an execution or order interface."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import time
import uuid

from .confluence_model import shadow_score, validate_shadow_artifact
from .domain import stamp, trading_day
from .orderflow_service import WorkspaceRepository
from .orderflow_workspace import VERSION
from .practice_records import write_once, checkpoint


def observe(artifact, document, now):
    """Required-feature/freshness gates precede inference; missing is not zero."""
    now = stamp(now)
    source = document.get('source', {})
    result = {'schema_version': 1, 'status': 'blocked', 'at': now.isoformat(),
              'contract_id': source.get('contract_id'), 'connection_id': source.get('connection_id'),
              'run_id': source.get('run_id'), 'receipt_sha256': source.get('receipt_sha256'),
              'execution_authorized': False, 'promotion_eligible': False}
    artifact = validate_shadow_artifact(artifact)
    model = artifact['model']
    result['model_sha256'] = model['model_sha256']
    result['artifact_sha256'] = artifact['artifact_sha256']
    if artifact.get('feature_version') != VERSION or not artifact.get('contract_ids'):
        return {**result, 'reason': 'MODEL_SOURCE_BINDING_REQUIRED'}
    if document.get('version') != VERSION or document.get('status') != 'live':
        return {**result, 'reason': 'LIVE_VERSIONED_FRAME_REQUIRED'}
    if not source.get('contract_id') or not source.get('connection_id'):
        return {**result, 'reason': 'MISSING_MARKET_IDENTITY'}
    if source['contract_id'] not in artifact['contract_ids']:
        return {**result, 'reason': 'MODEL_CONTRACT_MISMATCH'}
    if source.get('complete_read') is not True or document.get('coverage', {}).get('contiguous') is not True:
        return {**result, 'reason': 'INCOMPLETE_RECEIPT_COVERAGE'}
    try:
        at = stamp(document['as_of'])
        last = stamp(source['last_at'])
    except (KeyError, ValueError, TypeError):
        return {**result, 'reason': 'MISSING_AVAILABILITY_TIME'}
    if not 0 <= (now-at).total_seconds() <= 2 or not 0 <= (now-last).total_seconds() <= 2:
        return {**result, 'reason': 'STALE_OR_FUTURE_FRAME'}
    sessions = artifact.get('evaluation_sessions')
    if not isinstance(sessions, list) or not sessions or not all(isinstance(day, str) for day in sessions):
        return {**result, 'reason': 'MODEL_EVALUATION_BOUNDARY_REQUIRED'}
    if str(trading_day(last)) <= max(sessions):
        return {**result, 'reason': 'FRESH_POST_EVALUATION_SESSION_REQUIRED'}
    features = document.get('features', {})
    missing = [name for name in model['feature_names'] if features.get(name, {}).get('status') != 'ready'
               or type(features.get(name, {}).get('value')) not in (int, float)
               or not math.isfinite(features[name]['value'])]
    if missing:
        return {**result, 'reason': 'REQUIRED_FEATURES_UNAVAILABLE', 'missing': missing}
    values = {name: features[name]['value'] for name in model['feature_names']}
    score = shadow_score(artifact, values)
    # This is a scored observation. There is deliberately no conversion into a
    # Practice plan: selected-model promotion and provider certification are open.
    return {**result, **score, 'reason': 'RESEARCH_SHADOW_ONLY',
            'feature_values': values, 'feature_version': VERSION,
            'sampling_basis': 'latest_available_prefix_at_first_poll_in_minute; not_receipt_sample_parity',
            'probability_interpretation': 'uncalibrated_model_output_not_probability_of_profit',
            'practice_gate': {'status': 'not_authorized', 'required': [
                'fresh_independent_forward_evaluation', 'reviewed_strategy_geometry_and_model_promotion',
                'verified_complete_provider_trade_management', 'current_local_account_source_arming']}}


def run_shadow(root, model_path, *, run_id=None, seconds=300):
    if type(seconds) is not int or not 1 <= seconds <= 21600:
        raise ValueError('Shadow duration must be 1..21600 seconds')
    model_path = Path(model_path)
    if model_path.is_symlink():
        raise ValueError('Model symlink is not permitted')
    with model_path.open('rb') as handle:
        raw_model = handle.read(4*1024*1024+1)
    if len(raw_model) > 4*1024*1024:
        raise ValueError('Model exceeds shadow bound')
    artifact = validate_shadow_artifact(json.loads(raw_model))
    frozen_hash = hashlib.sha256(raw_model).hexdigest()
    root = Path(root)
    output = root/'reports'/'confluence-shadow'/('shadow-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8])
    output.mkdir(parents=True, exist_ok=False)
    write_once(output/'plan.json', {'schema_version': 1, 'model_file_sha256': frozen_hash,
               'run_id': run_id, 'seconds': seconds, 'execution_authorized': False})
    with (output/'model.json').open('xb') as handle:
        handle.write(raw_model); handle.flush(); os.fsync(handle.fileno())
    repository = WorkspaceRepository(root/'reports')
    previous = None
    count = 0
    reason = 'duration_limit'
    observations_hash = hashlib.sha256()
    start = time.monotonic()
    try:
        with (output/'observations.jsonl').open('x', encoding='utf-8', newline='\n') as stream:
            while time.monotonic()-start < seconds:
                now = datetime.now(timezone.utc)
                document = repository.document(run_id, now)
                source = document.get('source', {})
                # Match dataset's minute sampling cadence, with changed status
                # retained immediately. Never queue or execute suppressed signals.
                minute = str(source.get('last_at', ''))[:16]
                row = observe(artifact, document, now)
                key = (source.get('run_id'), source.get('connection_id'), minute, row['status'],
                       row['reason'], tuple(row.get('missing', [])))
                if key != previous:
                    encoded = json.dumps(row, allow_nan=False)+'\n'
                    stream.write(encoded); stream.flush(); os.fsync(stream.fileno())
                    observations_hash.update(encoded.encode('utf-8'))
                    checkpoint(output/'status.json', {**row, 'observations': count+1})
                    previous = key
                    count += 1
                time.sleep(.5)
    except KeyboardInterrupt:
        reason = 'operator_stop'
    except Exception as exc:
        reason = 'shadow_fault_'+type(exc).__name__
        raise
    finally:
        write_once(output/'FINAL.json', {'schema_version': 1, 'observations': count, 'reason': reason,
                   'execution_authorized': False, 'model_file_sha256': frozen_hash,
                   'observations_sha256': observations_hash.hexdigest(),
                   'stopped_at': datetime.now(timezone.utc).isoformat()})
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--run')
    parser.add_argument('--seconds', type=int, default=300)
    args = parser.parse_args()
    output = run_shadow(Path(__file__).resolve().parents[1], args.model, run_id=args.run, seconds=args.seconds)
    print('Shadow observations saved:', output, '; no broker orders')


if __name__ == '__main__':
    main()

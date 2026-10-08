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
from .confluence_observation import POLICY, ReceiptSampler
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
              'execution_authorized': False, 'promotion_eligible': False,
              'observation_policy': POLICY, 'sample_sha256': document.get('sample_sha256'),
              'sample_available_at': document.get('as_of'),
              'receipt_id': source.get('receipt_id'),
              'sampling_basis': POLICY}
    artifact = validate_shadow_artifact(artifact)
    model = artifact['model']
    result['model_sha256'] = model['model_sha256']
    result['artifact_sha256'] = artifact['artifact_sha256']
    if artifact.get('feature_version') != VERSION or not artifact.get('contract_ids'):
        return {**result, 'reason': 'MODEL_SOURCE_BINDING_REQUIRED'}
    if artifact.get('observation_policy') != POLICY:
        return {**result, 'reason': 'MODEL_OBSERVATION_POLICY_MISMATCH'}
    if document.get('observation_policy') != POLICY or not document.get('sample_sha256'):
        return {**result, 'reason': 'CAUSAL_RECEIPT_SAMPLE_REQUIRED'}
    if document.get('version') != VERSION or document.get('status') != 'live':
        return {**result, 'reason': 'LIVE_VERSIONED_FRAME_REQUIRED'}
    if not source.get('contract_id') or not source.get('connection_id'):
        return {**result, 'reason': 'MISSING_MARKET_IDENTITY'}
    if source['contract_id'] not in artifact['contract_ids']:
        return {**result, 'reason': 'MODEL_CONTRACT_MISMATCH'}
    if source.get('complete_read') is not True or document.get('coverage', {}).get('contiguous') is not True:
        return {**result, 'reason': 'INCOMPLETE_RECEIPT_COVERAGE'}
    if document.get('sample_reason'):
        return {**result, 'reason': document['sample_reason']}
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
            'probability_interpretation': 'uncalibrated_model_output_not_probability_of_profit',
            'practice_gate': {'status': 'not_authorized', 'required': [
                'fresh_independent_forward_evaluation', 'reviewed_strategy_geometry_and_model_promotion',
                'verified_complete_provider_trade_management', 'current_local_account_source_arming']}}


class ShadowSamples:
    """Bounded handoff from the repository's single reader to its polling owner."""
    MAX_PENDING = 2048

    def __init__(self):
        self.sampler = ReceiptSampler()
        self.pending = []

    def reset(self):
        if self.pending:
            raise RuntimeError('Unconsumed shadow samples before source switch')
        self.sampler.reset()

    def capture(self, engine, record, source):
        sample = self.sampler.capture(engine, record)
        if sample is not None:
            if len(self.pending) >= self.MAX_PENDING:
                raise RuntimeError('Shadow sample handoff bound exceeded')
            sample['source'].update(source)
            self.pending.append(sample)

    def drain(self, document):
        samples, self.pending = self.pending, []
        for sample in samples:
            # A prefix is causal, but incomplete/invalid/archive delivery cannot
            # become a current forward score. Keep every rejected sample.
            sample['source']['complete_read'] = document.get('source', {}).get('complete_read') is True
            if document.get('status') in ('archived', 'invalid', 'unavailable'):
                sample['status'] = document['status']
        return samples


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
               'run_id': run_id, 'seconds': seconds, 'execution_authorized': False,
               'observation_policy': POLICY})
    with (output/'model.json').open('xb') as handle:
        handle.write(raw_model); handle.flush(); os.fsync(handle.fileno())
    samples = ShadowSamples()
    repository = WorkspaceRepository(root/'reports', receipt_observer=samples)
    previous = None
    count = 0
    reason = 'duration_limit'
    observations_hash = hashlib.sha256()
    start = time.monotonic()
    try:
        with (output/'observations.jsonl').open('x', encoding='utf-8', newline='\n') as stream:
            while time.monotonic()-start < seconds:
                document = repository.document(run_id)
                # Replay can be slow: delivery freshness is measured after it,
                # independently of the causal cutoff used by the reader.
                now = datetime.now(timezone.utc)
                source = document.get('source', {})
                batch = samples.drain(document)
                if not batch:
                    # Retain transitions while waiting, without substituting a
                    # later poll for an already consumed minute receipt.
                    row = observe(artifact, document, now)
                    key = (source.get('run_id'), source.get('connection_id'),
                           row['status'], row['reason'], tuple(row.get('missing', [])))
                    batch_rows = [] if key == previous else [row]
                    previous = key
                else:
                    batch_rows = (observe(artifact, sample, datetime.now(timezone.utc)) for sample in batch)
                    previous = None
                for row in batch_rows:
                    encoded = json.dumps(row, allow_nan=False)+'\n'
                    if stream.tell()+len(encoded.encode('utf-8')) > 16*1024*1024:
                        raise RuntimeError('Shadow evidence byte bound exceeded')
                    stream.write(encoded); stream.flush(); os.fsync(stream.fileno())
                    observations_hash.update(encoded.encode('utf-8'))
                    checkpoint(output/'status.json', {**row, 'observations': count+1})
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

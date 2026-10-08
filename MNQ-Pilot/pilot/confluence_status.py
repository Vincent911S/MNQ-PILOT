"""Read-only shadow evidence summary. No model activation or broker transport."""
import hashlib
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from .confluence_model import validate_shadow_artifact
from .domain import stamp

RUN = re.compile(r'shadow-\d{8}T\d{6}Z-[a-f0-9]{8}\Z')


def read_bytes(path, limit):
    if path.is_symlink():
        raise ValueError('Evidence symlink')
    with path.open('rb') as handle:
        data = handle.read(limit+1)
    if len(data) > limit:
        raise ValueError('Evidence size bound')
    return data


def shadow_status(reports, now=None):
    now = stamp(now or datetime.now(timezone.utc))
    empty = {'schema_version': 1, 'status': 'unavailable',
             'reason': 'No frozen-model shadow run', 'model_sha256': None,
             'observations': None, 'last_observation': None,
             'execution_authorized': False, 'promotion_eligible': False}
    folder = Path(reports)/'confluence-shadow'
    if folder.is_symlink():
        return {**empty, 'status': 'invalid', 'reason': 'Shadow evidence path is invalid'}
    runs = sorted((p for p in folder.glob('shadow-*') if RUN.fullmatch(p.name)), reverse=True)
    if not runs:
        return empty
    run = runs[0]
    try:
        if run.is_symlink():
            raise ValueError('Shadow run symlink')
        raw_model = read_bytes(run/'model.json', 4*1024*1024)
        model = validate_shadow_artifact(json.loads(raw_model))
        plan = json.loads(read_bytes(run/'plan.json', 65536))
        model_hash = hashlib.sha256(raw_model).hexdigest()
        if plan.get('model_file_sha256') != model_hash or plan.get('execution_authorized') is not False:
            raise ValueError('Shadow plan identity mismatch')
        final_path = run/'FINAL.json'
        final = json.loads(read_bytes(final_path, 65536)) if final_path.exists() else None
        if final is not None:
            raw = read_bytes(run/'observations.jsonl', 16*1024*1024)
            lines = raw.splitlines()
            if (not isinstance(final, dict) or final.get('model_file_sha256') != model_hash
                    or final.get('execution_authorized') is not False
                    or hashlib.sha256(raw).hexdigest() != final.get('observations_sha256')
                    or type(final.get('observations')) is not int or final['observations'] != len(lines)
                    or (raw and not raw.endswith(b'\n'))):
                raise ValueError('Shadow final integrity mismatch')
            row = json.loads(lines[-1]) if lines else None
            count = len(lines)
        elif (run/'status.json').exists():
            row = json.loads(read_bytes(run/'status.json', 65536))
            count = row.get('observations')
        else:
            return {**empty, 'status': 'starting', 'reason': 'Waiting for first shadow observation', 'run_id': run.name}
        if row is not None and (not isinstance(row, dict)
                or row.get('artifact_sha256') != model['artifact_sha256']
                or row.get('model_sha256') != model['model']['model_sha256']
                or row.get('execution_authorized') is not False
                or row.get('promotion_eligible') is not False):
            raise ValueError('Shadow observation identity mismatch')
        public = {k: row[k] for k in ('status', 'reason', 'at', 'contract_id', 'connection_id',
                  'run_id', 'direction', 'expected_signed_points', 'missing', 'sampling_basis',
                  'observation_policy', 'sample_available_at', 'receipt_id', 'sample_sha256') if k in row} if row else None
        stale = row is not None and not 0 <= (now-stamp(row['at'])).total_seconds() <= 90
        return {**empty, 'status': 'archived' if final else 'stale' if stale else 'observing',
                'reason': final['reason'] if final else 'Shadow observations stopped updating' if stale else 'Last saved observation; not a current broker check',
                'run_id': run.name, 'model_sha256': model['model']['model_sha256'],
                'artifact_sha256': model['artifact_sha256'], 'observations': count,
                'last_observation': public}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return {**empty, 'status': 'invalid', 'reason': 'Shadow evidence failed integrity validation', 'run_id': run.name}

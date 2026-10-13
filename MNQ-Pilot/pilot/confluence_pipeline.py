"""Bounded offline evidence audit and orchestration; no collection or execution."""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
import re
import uuid

from .confluence_dataset import build_dataset, MAX_DATASET_BYTES, MAX_CORPUS_BYTES, MAX_DATASET_RECORDS
from .confluence_research import load_dataset, run_research, MAX_TRIALS
from .domain import stamp, trading_day
from .orderflow_service import apply_record, record_availability, MAX_LINE, MAX_FILE
from .receipt_stream import ReceiptFile, receipt_path, receipt_limit
from .research_receipts import research_receipt

ROOT = Path(__file__).resolve().parents[1]
MINIMUM_SESSIONS = 15
MAX_SOURCES = 100
MAX_RECEIPTS = 2_000_000
MAX_MANIFEST_BYTES = 16 * 1024 * 1024
MAX_STATUS_BYTES = 8 * 1024 * 1024
MAX_SOURCE_SESSIONS = 32
CAMPAIGN = re.compile(r'campaign-\d{8}T\d{6}Z-[0-9a-f]{8}\Z')
SOURCE = re.compile(r'(orderflow|practice-run)-\d{8}T\d{6}Z-[0-9a-f]{8}\Z')
NORMAL_STOPS = {'duration_limit', 'event_limit', 'event_limit_before_atomic_batch', 'operator_stop'}


class PipelineError(ValueError):
    """Fixed diagnostic code, with no provider payload or credentials."""


def canonical(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, separators=(',', ':'))


def seal(value):
    result = dict(value)
    result['sha256'] = hashlib.sha256(canonical(result).encode()).hexdigest()
    return result


def _write(path, value):
    with Path(path).open('x', encoding='utf-8', newline='\n') as handle:
        handle.write(canonical(value)+'\n')
        handle.flush()
        os.fsync(handle.fileno())


def _no_links(path):
    path = Path(path).absolute()
    for member in (path, *path.parents):
        if member.is_symlink() or (hasattr(member, 'is_junction') and member.is_junction()):
            raise PipelineError('symlink_or_junction_not_permitted')
    return path


def _object(pairs):
    value = {}
    for key, member in pairs:
        if key in value:
            raise PipelineError('duplicate_json_member')
        value[key] = member
    return value


def _nonfinite(_):
    raise PipelineError('nonfinite_json')


def _json(raw):
    try:
        value = json.loads(raw, object_pairs_hook=_object, parse_constant=_nonfinite)
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, PipelineError):
            raise
        raise PipelineError('malformed_json') from None
    if not isinstance(value, dict):
        raise PipelineError('json_object_required')
    return value


def _state(path):
    if isinstance(path, ReceiptFile):
        _no_links(path.run)
        value = receipt_path(path.run).stat()
        return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)
    value = _no_links(path).stat()
    if not path.is_file():
        raise PipelineError('regular_file_required')
    return (value.st_dev, value.st_ino, value.st_size, value.st_mtime_ns)


def _manifest(path):
    before = _state(path)
    if before[2] > MAX_MANIFEST_BYTES:
        raise PipelineError('manifest_size_bound')
    with path.open('rb') as handle:
        raw = handle.read(MAX_MANIFEST_BYTES+1)
    if len(raw) > MAX_MANIFEST_BYTES or _state(path) != before:
        raise PipelineError('manifest_changed_during_read')
    return _json(raw), hashlib.sha256(raw).hexdigest()


def _file_hash(path):
    path = research_receipt(path)
    before = _state(path)
    if before[2] > (receipt_limit(path) if isinstance(path,ReceiptFile) else MAX_FILE):
        raise PipelineError('source_size_bound')
    checksum = hashlib.sha256()
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024*1024), b''):
            checksum.update(block)
    if _state(path) != before:
        raise PipelineError('source_changed_during_read')
    return checksum.hexdigest(), before[2]


def _conservation(engine, expected_volume):
    if engine is None:
        return
    sides = sum(sum(level) for level in engine.profile_sides.values())
    market = sum(engine.market.profile.values())
    if sides != expected_volume or market != expected_volume or engine.observed_volume != expected_volume:
        raise PipelineError('session_volume_conservation_failed')
    if engine.market.current and sum(sum(v) for v in engine.market.footprint.values()) != engine.market.current.volume:
        raise PipelineError('footprint_volume_conservation_failed')


def _audit_one(directory, allow_practice):
    path = Path(directory).absolute()
    result = {'run_id': path.name, 'source_path': str(path), 'disposition': 'invalid',
              'kind': 'unknown', 'blockers': [], 'files': {}, 'sessions': {},
              'receipts': 0, 'trade_count': 0, 'trade_volume': 0,
              'source_status': 'exploratory', 'execution_authorized': False}
    try:
        _no_links(path)
        if not path.is_dir() or not SOURCE.fullmatch(path.name):
            raise PipelineError('explicit_capture_directory_required')
        practice = path.name.startswith('practice-run-')
        result['kind'] = 'practice_exploratory' if practice else 'orderflow_capture'
        if practice and not allow_practice:
            result.update(disposition='excluded', blockers=['practice_requires_explicit_opt_in'])
            return result
        plan, plan_hash = _manifest(path/'plan.json')
        final, final_hash = _manifest(path/'FINAL.json')
        result['files'].update({'plan.json': plan_hash, 'FINAL.json': final_hash})
        if type(final.get('schema_version')) is not int or final['schema_version'] != 1:
            raise PipelineError('final_schema_invalid')
        expected_hash = final.get('receipt_sha256' if practice else 'receipts_sha256')
        expected_count = final.get('receipt_count' if practice else 'receipts')
        if not isinstance(expected_hash, str) or not re.fullmatch('[0-9a-f]{64}', expected_hash):
            raise PipelineError('final_receipt_hash_required')
        continuous = not practice and plan.get('continuous') is True
        event_limit = 50_000_000 if continuous else MAX_RECEIPTS
        if type(expected_count) is not int or not 0 <= expected_count <= event_limit:
            raise PipelineError('final_receipt_count_bound')
        created = stamp(plan['created_at'])
        finished = stamp(final['snapshot_at' if practice else 'finished_at'])
        if finished < created:
            raise PipelineError('final_precedes_plan')
        exclusions = []
        if practice:
            contract_id = final.get('contract_id')
            connection_id = None
            result['scope_note'] = 'Preserved market receipts only; broker run status is not strategy certification.'
        else:
            contract, contract_hash = _manifest(path/'contract.json')
            result['files']['contract.json'] = contract_hash
            contract_id = contract.get('id')
            connection_id = plan.get('connection_id')
            if (plan.get('schema_version') != 1 or plan.get('mode') != 'market_only'
                    or plan.get('broker_orders_enabled') is not False
                    or final.get('broker_orders_enabled') is not False
                    or final.get('connection_id', connection_id) != connection_id
                    or not isinstance(connection_id, str) or not connection_id):
                raise PipelineError('market_only_scope_or_identity_invalid')
            if continuous and (not isinstance(receipt_path(path), ReceiptFile) or
                               not receipt_path(path).sealed or final.get('receipts_sealed') is not True):
                raise PipelineError('continuous_capture_not_sealed')
            if type(plan.get('seconds')) is not int or not 10 <= plan['seconds'] <= (86400 if continuous else 21600):
                raise PipelineError('capture_duration_bound')
            if type(plan.get('max_events')) is not int or not 1 <= plan['max_events'] <= event_limit:
                raise PipelineError('capture_event_bound')
            if expected_count > plan['max_events']:
                raise PipelineError('capture_exceeded_event_bound')
            if final.get('subscriptions_acknowledged') is not True:
                exclusions.append('subscriptions_not_acknowledged')
            stops = NORMAL_STOPS | ({'session_rollover','session_rollover_before_atomic_batch'} if continuous else set())
            if final.get('stop_reason') not in stops or final.get('status') != 'archived':
                exclusions.append('capture_stop_not_successful')
            result['stop_reason'] = final.get('stop_reason') if final.get('stop_reason') in stops else 'fault_or_unknown'
            if contract.get('tickSize') != .25 or contract.get('tickValue') != .5:
                raise PipelineError('contract_geometry_not_mnq')
        if not isinstance(contract_id, str) or not contract_id:
            raise PipelineError('contract_identity_required')
        manifest = plan.get('source_sha256')
        if not isinstance(manifest, dict) or not manifest or any(not isinstance(v, str) or not re.fullmatch('[0-9a-f]{64}', v) for v in manifest.values()):
            raise PipelineError('source_code_provenance_required')
        receipt = receipt_path(path)
        before = _state(receipt)
        if before[2] > (receipt_limit(path) if isinstance(receipt,ReceiptFile) else MAX_FILE):
            raise PipelineError('source_size_bound')
        checksum = hashlib.sha256()
        engine = None
        current_session = None
        session_volume = 0
        first_available = last_available = None
        counts = Counter()
        with receipt.open('rb') as handle:
            while True:
                raw = handle.readline(MAX_LINE+1)
                if not raw:
                    break
                if len(raw) > MAX_LINE or not raw.endswith(b'\n'):
                    raise PipelineError('oversized_or_incomplete_receipt')
                checksum.update(raw)
                result['receipts'] += 1
                if result['receipts'] > event_limit:
                    raise PipelineError('receipt_count_bound')
                row = _json(raw)
                available = record_availability(row)
                if available < created or available > finished:
                    raise PipelineError('receipt_outside_capture_clock_scope')
                if last_available is not None and available < last_available:
                    raise PipelineError('regressing_stream_availability')
                kind = row.get('kind', 'trade')
                if kind == 'trade':
                    identity = row.get('identity', row.get('event'))
                    day = trading_day(stamp(identity['timestamp']))
                    if current_session is not None and day != current_session:
                        _conservation(engine, session_volume)
                        session_volume = 0
                    elif engine and engine.market.current and engine.market.current.timestamp != stamp(identity['timestamp']).replace(second=0, microsecond=0).isoformat():
                        _conservation(engine, session_volume)
                    current_session = day
                    session = result['sessions'].setdefault(day, {'trades': 0, 'volume': 0})
                    if len(result['sessions']) > MAX_SOURCE_SESSIONS:
                        raise PipelineError('source_session_bound')
                    if counts['trade'] == 0 and identity.get('sequence') != 1:
                        raise PipelineError('trade_receipts_do_not_start_at_one')
                elif kind == 'depth':
                    if row['envelope'].get('provider') != 'projectx' or row.get('phase') not in ('pre_ack','post_ack'):
                        raise PipelineError('depth_source_identity_invalid')
                    if counts['depth'] == 0 and row['envelope'].get('receipt_sequence') != 1:
                        raise PipelineError('depth_receipts_do_not_start_at_one')
                engine = apply_record(engine, row)
                if engine.invalid or engine.contract_id != contract_id or (connection_id is not None and engine.connection_id != connection_id):
                    raise PipelineError('receipt_identity_or_continuity_invalid')
                connection_id = engine.connection_id
                counts[kind] += 1
                first_available = first_available or available
                last_available = available
                if kind == 'trade':
                    volume = engine.last.volume
                    session_volume += volume
                    session['trades'] += 1
                    session['volume'] += volume
                    result['trade_count'] += 1
                    result['trade_volume'] += volume
        if engine:
            engine.depth_transport.require_complete()
        _conservation(engine, session_volume)
        if _state(receipt) != before:
            raise PipelineError('source_changed_during_audit')
        observed_hash = checksum.hexdigest()
        if observed_hash != expected_hash or result['receipts'] != expected_count:
            raise PipelineError('final_receipt_hash_or_count_mismatch')
        result['files']['receipts.jsonl'] = observed_hash
        result.update(bytes=before[2], contract_id=contract_id, connection_id=connection_id,
                      receipt_kinds=dict(counts), first_available_at=first_available.isoformat() if first_available else None,
                      last_available_at=last_available.isoformat() if last_available else None,
                      volume_conserved=True, exchange_continuity_verified=False,
                      conservative_availability_records=engine.conservative_availability_records if engine else 0,
                      observed_quote_records=counts['quote'], observed_depth_records=counts['depth'],
                      missing_event_kinds=[kind for kind in ('quote','depth') if not counts[kind]],
                      depth_observation_status=engine.snapshot(last_available, archived=True)['liquidity']['status'] if engine else 'unavailable',
                      synchronized_depth_verified=False, full_session_verified=False,
                      trade_silence_observed=bool(engine and 'TRADE_SILENCE_OBSERVED' in engine.issues),
                      conservation_basis='full received-session profile and every completed/current footprint; retained chart history may be shorter')
        if not practice and first_available and (last_available-first_available).total_seconds() > plan['seconds']+2:
            raise PipelineError('receipts_exceed_capture_duration')
        if not counts['trade']:
            exclusions.append('no_observed_trades')
        result.update(disposition='excluded' if exclusions else 'accepted', blockers=exclusions)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        code = str(exc) if isinstance(exc, PipelineError) else 'source_validation_'+type(exc).__name__
        result.update(disposition='invalid', blockers=[code])
    return result


def audit_sources(source_dirs, *, allow_practice=False):
    """Read-only, streaming validation; observed sessions are not labeled sessions."""
    if type(allow_practice) is not bool:
        raise PipelineError('practice_opt_in_must_be_boolean')
    paths = [Path(p).absolute() for p in source_dirs]
    if not 1 <= len(paths) <= MAX_SOURCES:
        raise PipelineError('explicit_source_count_bound')
    preflight_bytes = 0
    for path in paths:
        try:
            preflight_bytes += _state(receipt_path(path))[2]
        except (OSError, ValueError):
            pass  # The detailed audit retains the individual failure below.
    if preflight_bytes > MAX_CORPUS_BYTES:
        sources = [{'run_id': path.name, 'source_path': str(path), 'disposition': 'invalid',
                    'kind': 'unknown', 'blockers': ['combined_source_byte_bound'], 'files': {},
                    'sessions': {}, 'execution_authorized': False} for path in paths]
    else:
        sources = [_audit_one(path, allow_practice) for path in paths]
    seen_paths, seen_hashes, seen_connections = set(), set(), set()
    total = 0
    for item, path in zip(sources, paths):
        if item['disposition'] != 'accepted':
            continue
        identity = str(path.resolve())
        checksum = item['files']['receipts.jsonl']
        connection = (item['contract_id'], item['connection_id'])
        if identity in seen_paths or checksum in seen_hashes or connection in seen_connections:
            item.update(disposition='invalid', blockers=['duplicate_or_overlapping_source'])
        seen_paths.add(identity); seen_hashes.add(checksum); seen_connections.add(connection)
        total += item['bytes']
    if total > MAX_CORPUS_BYTES:
        for item in sources:
            if item['disposition'] == 'accepted':
                item.update(disposition='invalid', blockers=['combined_source_byte_bound'])
    counts = dict(Counter(item['disposition'] for item in sources))
    sessions = sorted({day for item in sources if item['disposition'] == 'accepted' for day in item['sessions']})
    blockers = sorted({code for item in sources for code in item['blockers']})
    return seal({'schema_version': 1, 'status': 'invalid' if counts.get('invalid') else 'audited',
                 'sources': sources, 'source_counts': {key: counts.get(key, 0) for key in ('accepted','excluded','invalid')},
                 'observed_sessions': sessions, 'observed_session_count': len(sessions),
                 'required_sessions': MINIMUM_SESSIONS, 'blockers': blockers,
                 'execution_authorized': False, 'promotion_eligible': False})


def _revalidate(audit):
    for item in audit['sources']:
        if item['disposition'] != 'accepted':
            continue
        root = Path(item['source_path'])
        for name, expected in item['files'].items():
            actual, _ = _file_hash(root/name)
            if actual != expected:
                raise PipelineError('source_changed_after_audit')


def _cost(value):
    if type(value) not in (int, float) or not math.isfinite(value) or value < 0:
        raise PipelineError('explicit_nonnegative_cost_required')
    return float(value)


def run_campaign(source_dirs, *, commission_per_side_usd, slippage_per_side_usd,
                 max_trials=500, seed=1729, reports_root=ROOT/'reports',
                 allow_practice=False, campaign_id=None):
    """Audit explicit final evidence, build shared labels, evaluate without activation."""
    commission, slippage = _cost(commission_per_side_usd), _cost(slippage_per_side_usd)
    if commission+slippage <= 0 or type(max_trials) is not int or not 1 <= max_trials <= MAX_TRIALS or type(seed) is not int:
        raise PipelineError('invalid_cost_or_trial_budget')
    paths = [Path(p).absolute() for p in source_dirs]
    if not 1 <= len(paths) <= MAX_SOURCES:
        raise PipelineError('explicit_source_count_bound')
    campaign_id = campaign_id or 'campaign-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'-'+uuid.uuid4().hex[:8]
    if not isinstance(campaign_id, str) or not CAMPAIGN.fullmatch(campaign_id):
        raise PipelineError('invalid_campaign_id')
    reports = _no_links(Path(reports_root).absolute())
    output = _no_links(reports/'confluence-pipeline'/campaign_id)
    output.mkdir(parents=True, exist_ok=False)
    plan = seal({'schema_version': 1, 'campaign_id': campaign_id, 'mode': 'offline_research_only',
                 'source_directories': [str(p) for p in paths], 'allow_practice': allow_practice,
                 'minimum_sessions': MINIMUM_SESSIONS, 'horizon_seconds': 60,
                 'resource_limits': {'raw_corpus_bytes': MAX_CORPUS_BYTES,
                                     'source_bytes': MAX_FILE, 'sources': MAX_SOURCES,
                                     'dataset_bytes': MAX_DATASET_BYTES,
                                     'accepted_and_rejected_observations': MAX_DATASET_RECORDS},
                 'commission_per_side_usd': commission, 'slippage_per_side_usd': slippage,
                 'max_trials': max_trials, 'seed': seed,
                 'source_sha256': {name: hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest()
                                   for name in ('confluence_pipeline.py','confluence_dataset.py','confluence_research.py',
                                                'confluence_model.py','orderflow_workspace.py','orderflow_service.py',
                                                'depth_transport.py','empirical_depth.py','projectx_depth.py','domain.py')},
                 'execution_authorized': False, 'promotion_eligible': False})
    _write(output/'plan.json', plan)
    result = {'schema_version': 1, 'campaign_id': campaign_id, 'status': 'failed',
              'plan_sha256': plan['sha256'], 'audit_sha256': None, 'source_counts': {},
              'eligible_sessions': 0, 'required_sessions': MINIMUM_SESSIONS, 'observations': 0,
              'blockers': [], 'research_report': None, 'execution_authorized': False, 'promotion_eligible': False}
    try:
        audit = audit_sources(paths, allow_practice=allow_practice)
        _write(output/'audit.json', audit)
        result.update(audit_sha256=audit['sha256'], source_counts=audit['source_counts'])
        accepted = [Path(item['source_path'])/'receipts.jsonl' for item in audit['sources'] if item['disposition']=='accepted']
        if audit['status']=='invalid' or not accepted:
            result.update(status='blocked', blockers=audit['blockers'] or ['no_eligible_finalized_sources'])
        else:
            _revalidate(audit)
            dataset_path = output/'dataset.jsonl'
            metadata = build_dataset(accepted, dataset_path, horizon_seconds=60)
            _revalidate(audit)
            if metadata['source']['examples']:
                _, records, _ = load_dataset(dataset_path)
                sessions = sorted({r.session for r in records})
                result.update(eligible_sessions=len(sessions), observations=len(records), session_dates=sessions)
                del records
            result['dataset_sha256'] = metadata['dataset_sha256']
            if result['observations'] == 0:
                result.update(status='insufficient_data', blockers=['no_completed_labels', 'need_15_distinct_labeled_futures_sessions'])
            else:
                # Immediate revalidation guards audit/build races before any evaluation.
                _revalidate(audit)
                report = run_research(dataset_path, _no_links(reports/'confluence'/campaign_id),
                                      max_trials=max_trials, seed=seed, minimum_sessions=MINIMUM_SESSIONS,
                                      commission_per_side_usd=commission, slippage_per_side_usd=slippage,
                                      holdout_registry_dir=_no_links(reports.parent/'data'/'confluence-holdouts'))
                _revalidate(audit)
                result.update(status=report['status'], research_report='confluence/'+campaign_id+'/report.json',
                              research_report_sha256=report['report_sha256'])
                if result['eligible_sessions'] < MINIMUM_SESSIONS:
                    result['blockers'] = ['need_15_distinct_labeled_futures_sessions']
                elif report['status'] != 'research_only':
                    result['blockers'] = [report.get('reason','research_incomplete')]
                else:
                    result['blockers'] = ['fresh_forward_receipt_policy_evaluation_required',
                                          'fresh_frozen_model_shadow_evidence_required', 'explicit_promotion_review_required',
                                          'provider_managed_practice_certification_required']
            result['sessions_remaining'] = max(0, MINIMUM_SESSIONS-result['eligible_sessions'])
    except (OSError, ValueError, TypeError, KeyError, AttributeError, OverflowError) as exc:
        result.update(status='failed', blockers=[str(exc) if isinstance(exc, PipelineError) else 'pipeline_'+type(exc).__name__])
    final = seal(result)
    _write(output/'result.json', final)
    return final


def _read_verified(path):
    _no_links(path)
    with path.open('rb') as handle:
        raw = handle.read(MAX_STATUS_BYTES+1)
    if len(raw) > MAX_STATUS_BYTES:
        raise PipelineError('status_size_bound')
    value = _json(raw)
    claimed = value.pop('sha256', None)
    if claimed != hashlib.sha256(canonical(value).encode()).hexdigest():
        raise PipelineError('status_hash_mismatch')
    value['sha256'] = claimed
    return value


def pipeline_status(reports_root=ROOT/'reports', campaign_id=None):
    """Read-only compact projection; checks immutable campaign hash bindings."""
    unavailable = {'schema_version': 1, 'status': 'unavailable', 'campaign_id': None,
                   'source_counts': {}, 'eligible_sessions': 0, 'required_sessions': MINIMUM_SESSIONS,
                   'observations': 0, 'blockers': ['no_offline_campaign'], 'research_report': None,
                   'execution_authorized': False, 'promotion_eligible': False}
    try:
        folder = _no_links(Path(reports_root).absolute()/'confluence-pipeline')
        if campaign_id is not None:
            if not isinstance(campaign_id,str) or not CAMPAIGN.fullmatch(campaign_id):
                raise PipelineError('invalid_campaign_id')
        else:
            names = sorted(p.name for p in folder.iterdir() if CAMPAIGN.fullmatch(p.name)) if folder.exists() else []
            if not names:
                return unavailable
            campaign_id = names[-1]
        path = _no_links(folder/campaign_id)
        if not (path/'result.json').exists():
            return {**unavailable, 'campaign_id': campaign_id, 'status': 'incomplete', 'blockers': ['campaign_not_finalized']}
        result = _read_verified(path/'result.json')
        plan = _read_verified(path/'plan.json')
        if (result.get('schema_version') != 1 or result.get('campaign_id') != campaign_id
                or result.get('status') not in ('failed','blocked','insufficient_data','research_only','holdout_already_consumed')
                or plan.get('minimum_sessions') != MINIMUM_SESSIONS or plan.get('mode') != 'offline_research_only'
                or result.get('plan_sha256') != plan['sha256']
                or result.get('execution_authorized') is not False or result.get('promotion_eligible') is not False
                or result.get('required_sessions') != MINIMUM_SESSIONS):
            raise PipelineError('campaign_binding_invalid')
        if result.get('audit_sha256') is not None:
            audit = _read_verified(path/'audit.json')
            if result['audit_sha256'] != audit['sha256']:
                raise PipelineError('audit_binding_invalid')
        report_summary = None
        if result.get('research_report'):
            expected = 'confluence/'+campaign_id+'/report.json'
            if result['research_report'] != expected:
                raise PipelineError('research_path_invalid')
            report, _ = _manifest(Path(reports_root)/expected)
            claimed = report.pop('report_sha256',None)
            if claimed != result.get('research_report_sha256') or claimed != hashlib.sha256(canonical(report).encode()).hexdigest():
                raise PipelineError('research_report_binding_invalid')
            report_summary = {key: report.get(key) for key in ('status','reason')}
            report_summary['report_sha256'] = claimed
        public = {key: result[key] for key in ('schema_version','campaign_id','status','source_counts','eligible_sessions',
                  'required_sessions','observations','sessions_remaining','blockers','research_report',
                  'execution_authorized','promotion_eligible') if key in result}
        public['research_report'] = report_summary
        public['result_sha256'] = result['sha256']
        if len(canonical(public)) > 65536:
            raise PipelineError('public_status_size_bound')
        return public
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {**unavailable, 'campaign_id': campaign_id, 'status': 'invalid', 'blockers': ['campaign_integrity_check_failed']}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sources = parser.add_mutually_exclusive_group(required=True)
    sources.add_argument('--input', type=Path, nargs='+', help='Explicit finalized capture directories')
    sources.add_argument('--latest-capture', action='store_true', help='Audit the newest local market capture; never fall back past incomplete or failed evidence')
    parser.add_argument('--allow-practice', action='store_true')
    parser.add_argument('--commission-per-side-usd', type=float, required=True)
    parser.add_argument('--slippage-per-side-usd', type=float, required=True)
    parser.add_argument('--max-trials', type=int, default=500)
    parser.add_argument('--audit-only', action='store_true')
    args = parser.parse_args(argv)
    if args.latest_capture:
        folder = _no_links(ROOT/'reports'/'orderflow')
        available = sorted((p for p in folder.glob('orderflow-*') if SOURCE.fullmatch(p.name)), reverse=True)
        if not available:
            parser.error('No market capture yet. Run Collect-Orderflow-Research first; credentials stay local.')
        args.input = [available[0]]
    if args.audit_only:
        result = audit_sources(args.input, allow_practice=args.allow_practice)
        print(canonical({k:result[k] for k in ('status','source_counts','observed_session_count','blockers')}))
    else:
        result = run_campaign(args.input, allow_practice=args.allow_practice,
                              commission_per_side_usd=args.commission_per_side_usd,
                              slippage_per_side_usd=args.slippage_per_side_usd,max_trials=args.max_trials)
        print(canonical({k:result[k] for k in ('status','campaign_id','eligible_sessions','observations','blockers')}))
    return 0 if result['status'] not in ('failed','invalid','blocked') else 1


if __name__ == '__main__':
    raise SystemExit(main())

"""Explicit zero-entry shadow restart only; never recovery of traded accounts."""
from datetime import datetime, timezone
from pathlib import Path
import re

from .combined_policy import METHOD, VARIANTS, risk_limits
from .domain import trading_day
from .learned_data import utc
from .research_team_evidence import read_json


def empty_continuation(root, name, now=None, *, allow_source_stale=False):
    now = now or datetime.now(timezone.utc)
    if not re.fullmatch(r'combined-\d{8}T\d{6}Z-[a-f0-9]{8}', name):
        raise ValueError('Invalid prior experiment name')
    folder = Path(root)/'reports'/'combined-shadow'/name
    if folder.is_symlink(): raise ValueError('Prior experiment symlink')
    plan, plan_hash = read_json(folder/'plan.json')
    finals = list(folder.glob('live-final-*.json'))
    if len(finals) != 1: raise ValueError('One retained terminal outcome required')
    final, final_hash = read_json(finals[0])
    if (plan.get('method') != METHOD or plan.get('orders_enabled') is not False or
            plan.get('risk_limits') != risk_limits() or final.get('method') != METHOD or
            final.get('run_id') != name or final.get('status') != 'stopped' or
            final.get('reason') not in (('OBSERVER_STOPPED', 'SOURCE_STALE') if allow_source_stale
                                       else ('OBSERVER_STOPPED',)) or final.get('orders_enabled') is not False or
            final.get('practice_activation_allowed') is not False or
            utc(final['at']) > now or trading_day(utc(final['at'])) != trading_day(now)):
        raise ValueError('Prior experiment is not a compatible stopped shadow')
    results = final.get('results', [])
    if len(results) != len(VARIANTS) or {r.get('variant') for r in results} != set(VARIANTS):
        raise ValueError('Missing virtual-account evidence')
    for row in results:
        if (any(row.get(k) != 0 for k in ('attempts','losses','net_usd','open_orders','open_positions','open_quantity')) or
                row.get('censored') is not False or row.get('fills') != [] or row.get('orders') != []):
            raise ValueError('Only uncensored zero-entry accounts may continue here')
    hashes = {str((folder/'plan.json').resolve()): plan_hash, str(finals[0].resolve()): final_hash}
    starts, contracts = [], set()
    for path, digest in final.get('decision_hashes', {}).items():
        path = Path(path)
        if path.resolve().parent.parent != folder.resolve() or path.name != 'decisions.json' or path.parent.is_symlink():
            raise ValueError('Decision outside prior experiment')
        decision, actual = read_json(path)
        if actual != digest or decision.get('run_id') != name or decision.get('orders_enabled') is not False:
            raise ValueError('Prior decisions changed')
        contracts.add(decision['contract_id'])
        starts.extend(utc(d['decision_at']) for d in decision['decisions'])
        hashes[str(path.resolve())] = digest
    inherited = plan.get('empty_run_continuation')
    if inherited: starts.append(utc(inherited['risk_window_start']))
    if not starts or len(contracts) != 1 or trading_day(min(starts)) != trading_day(now):
        raise ValueError('Cannot establish prior risk window and contract')
    return {'previous_run': name, 'risk_window_start': min(starts).isoformat(),
            'contract_id': contracts.pop(), 'source_hashes': hashes,
            'previous_stop_reason': final['reason'],
            'continuity': 'separate_source_segment_no_gap_reconstruction',
            'counts_preserved': True, 'orders_enabled': False}

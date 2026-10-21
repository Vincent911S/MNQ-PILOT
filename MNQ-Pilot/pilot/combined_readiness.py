"""Read-only offline Practice preparation. Never arms accounts or contacts a broker."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re

from .combined_practice_setup import validate_shadow_result
from .research_team_evidence import read_json

RUN = re.compile(r'combined-\d{8}T\d{6}Z-[a-f0-9]{8}')


def readiness(root, run=None):
    root = Path(root).resolve()
    base = root/'reports/combined-shadow'
    if run is None:
        candidates = sorted(p for p in base.glob('combined-*') if RUN.fullmatch(p.name))
        run = candidates[-1] if candidates else None
    report = {'schema_version':1, 'checked_at':datetime.now(timezone.utc).isoformat(),
        'status':'blocked', 'orders_enabled':False, 'practice_activation_allowed':False,
        'scope':'offline_engineering_preparation_not_account_authorization',
        'run':None, 'live_observation':None, 'replay_checks':[],
        'engineering_shadow_verified':False, 'blockers':[],
        'required_local_steps':['fresh_matching_code_read_only_account_preview',
            'prior_account_history_and_reservation_reconciliation',
            'exact_local_combined_preview_approval', 'fresh_local_execution_confirmation'],
        'research_note':'Distinct-session research and unseen evaluation remain separate; no profitability claim.'}
    if run is None:
        report['blockers'].append('NO_COMBINED_SHADOW_RUN')
        return report
    run = Path(run)
    if (run.is_symlink() or run.resolve().parent != base or not RUN.fullmatch(run.name)):
        raise ValueError('Expected retained local combined run')
    run = run.resolve()
    report['run'] = run.name
    live = run/'live-simulation.json'
    if live.exists():
        try:
            doc, digest = read_json(live)
            rows = doc['results']
            if not isinstance(rows,list) or doc.get('orders_enabled') is not False:
                raise ValueError('Invalid live evidence')
            report['live_observation'] = {'sha256':digest, 'status':doc.get('status'),
                'reason':doc.get('reason'), 'at':doc.get('at'),
                'accounts':[{k:r.get(k) for k in ('variant','attempts','losses','net_usd',
                    'open_orders','open_positions','censored')} for r in rows],
                'quote_timing_fault':doc.get('quote_timing_fault')}
            if any(r.get('censored') is not False or r.get('open_orders') != 0 or
                   r.get('open_positions') != 0 for r in rows):
                report['blockers'].append('LIVE_OUTCOMES_UNRESOLVED_OR_CENSORED')
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            report['blockers'].append('LIVE_EVIDENCE_INVALID')
    # Reuse the actual activation validator rather than invent a weaker readiness rule.
    paths = sorted(run.glob('replay-*/result.json'))
    if len(paths) > 100:
        report['blockers'].append('REPLAY_INVENTORY_LIMIT')
        return report
    for path in paths:
        check = {'path':str(path), 'verified':False}
        try:
            check['review'] = validate_shadow_result(root, path)
            check['verified'] = True
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            # Do not echo malformed evidence or arbitrary exception strings to the UI.
            check['error_type'] = type(exc).__name__
            check['reason'] = 'REPLAY_NOT_ACCEPTED_BY_ACTIVATION_VALIDATOR'
        report['replay_checks'].append(check)
    report['engineering_shadow_verified'] = any(c['verified'] for c in report['replay_checks'])
    if not report['engineering_shadow_verified']:
        report['blockers'].append('NONEMPTY_FLAT_UNCENSORED_MATCHING_CODE_COMPOSITE_REPLAY_REQUIRED')
    if not report['blockers']:
        report['status'] = 'offline_evidence_ready_for_local_preview'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path)
    args = parser.parse_args()
    result = readiness(Path(__file__).resolve().parents[1], args.run)
    print(json.dumps(result,indent=2))
    return 0 if result['status']=='offline_evidence_ready_for_local_preview' else 2


if __name__ == '__main__':
    raise SystemExit(main())

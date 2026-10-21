"""Explicit engineering shadow review and fresh local Practice preview approval."""
import argparse
from dataclasses import asdict, replace
from datetime import datetime, timezone, timedelta
from pathlib import Path
import subprocess
import sys
import re

from .combined_policy import METHOD
from .combined_practice_policy import CombinedPracticePolicy
from .combined_replay import load_decisions, evaluation_code_hashes
from .receipt_stream import receipt_sha256
from .learned_data import sha256_file, utc
from .practice_policy import PracticeFault
from .practice_records import checkpoint, write_once, retained_runs
from .research_team_evidence import read_json


def runtime_preflight(root):
    root = Path(root)
    python = root/('.venv-learned/Scripts/python.exe' if sys.platform == 'win32' else '.venv-learned/bin/python')
    result = subprocess.run([str(python), '-B', '-m', 'pilot.combined_shadow', '--preflight'],
        cwd=root, capture_output=True, timeout=60, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if result.returncode:
        raise PracticeFault('Optional Kronos/Nautilus runtime preflight blocked; retained diagnostics available')


def validate_shadow_result(root, path, *, contract_id=None):
    root, path = Path(root).resolve(), Path(path).resolve()
    run = path.parent.parent
    if path.name != 'result.json' or run.parent != root/'reports/combined-shadow':
        raise PracticeFault('Expected retained native combined replay result')
    result, digest = read_json(path)
    plan, plan_hash = read_json(path.parent/'plan.json')
    if (result.get('method') != METHOD or result.get('status') != 'completed' or
            result.get('orders_enabled') is not False or result.get('practice_activation_allowed') is not False):
        raise PracticeFault('Shadow is not verified engineering evidence')
    if (plan.get('method') != METHOD or plan.get('orders_enabled') is not False or
            plan.get('evaluation') != 'forward_decisions_later_native_quote_replay' or
            result.get('replay_plan_sha256') != plan_hash or
            plan.get('evaluation_code_sha256') != evaluation_code_hashes()):
        raise PracticeFault('Expected frozen native forward replay plan')
    decisions = plan['retained_decisions']
    sources = {d.get('source', {}).get('run_id') for d in decisions if d.get('status') == 'candidate'}
    if len(sources) != 1:
        raise PracticeFault('One real forward source is required')
    source = sources.pop()
    if not isinstance(source,str) or not re.fullmatch(r'orderflow-\d{8}T\d{6}Z-[a-f0-9]{8}',source):
        raise PracticeFault('Invalid shadow capture identity')
    capture = root/'reports/orderflow'/source
    docs, combined_hash = load_decisions(root, run, capture)
    if (plan.get('decision_hashes') != {p:h for _,p,h in docs} or
            decisions != [d for doc,_,_ in docs for d in doc['decisions']]):
        raise PracticeFault('Native replay does not cover the current frozen decision set')
    contracts = {doc['contract_id'] for doc,_,_ in docs}
    if len(contracts) != 1 or (contract_id is not None and contracts != {contract_id}):
        raise PracticeFault('Shadow contract differs from Practice contract')
    if (plan.get('combined_plan_sha256') != combined_hash or
            sha256_file(capture/'FINAL.json') != plan['final_sha256'] or
            receipt_sha256(capture) != plan['receipt_sha256']):
        raise PracticeFault('Shadow source changed')
    selected = [r for r in result['results'] if r.get('variant') == 'kronos_flow_qwen']
    if (len(selected) != 1 or selected[0].get('engine') != 'NautilusTrader' or
            selected[0].get('version') != '1.231.0' or selected[0].get('censored') is not False or
            selected[0].get('open_orders') != 0 or selected[0].get('open_positions') != 0 or
            selected[0].get('quote_gap_active',False) is not False or
            selected[0].get('unconsumed_decisions') != 0 or len(selected[0].get('fills', [])) < 2):
        raise PracticeFault('Nonempty, flat, uncensored native composite shadow required')
    return {'result_path':str(path), 'result_sha256':digest, 'plan_sha256':plan_hash,
            'net_usd':selected[0]['net_usd'], 'fills':len(selected[0]['fills']),
            'scope':'engineering_only_not_strategy_profitability_or_live_promotion'}


def validate_activation(root, manifest, *, full=True):
    review = manifest.get('combined_shadow_review')
    if not isinstance(review, dict):
        raise PracticeFault('Combined shadow must be reviewed before Practice execution')
    if full:
        checked = validate_shadow_result(root, review['result_path'], contract_id=manifest['policy']['contract_id'])
        if checked != review:
            raise PracticeFault('Reviewed shadow evidence changed')
    else:
        # Fast-path check only hashes the compact approved report/plan. Full
        # capture verification happens before account startup, never on ticks.
        path = Path(review['result_path'])
        if sha256_file(path) != review['result_sha256'] or sha256_file(path.parent/'plan.json') != review['plan_sha256']:
            raise PracticeFault('Reviewed shadow binding changed')


def approve_preview(root, preview_id, shadow_path, *, confirm=input, clock=lambda: datetime.now(timezone.utc)):
    from .practice_candidate import baseline_fingerprint, source_hashes
    root = Path(root)
    folder = root/'reports/practice-runs'
    manifest_path = folder/'candidate-combined-manifest.json'
    manifest, _ = read_json(manifest_path)
    policy = CombinedPracticePolicy(**manifest['policy'])
    runs = retained_runs(folder, policy.account_id)
    preview = next((r for r in runs if r['run_id'] == preview_id), None)
    if (not preview or preview.get('mode') != 'preview' or preview.get('status') != 'stopped' or
            preview.get('market_verified') is not True or preview.get('reconciled_flat') is not True or
            preview.get('plan', {}).get('policy', {}).get('experiment') != 'combined-learned-v1' or
            preview['plan']['source_sha256'] != source_hashes() or
            not 0 <= (clock()-utc(preview['snapshot_at'])).total_seconds() <= 3600):
        raise PracticeFault('Fresh successful matching-code combined preview required')
    checked = validate_shadow_result(root, shadow_path, contract_id=policy.contract_id)
    preflight, _ = read_json(folder/preview_id/'preflight.json')
    phrase = f'APPROVE COMBINED PREVIEW {policy.account_id}'
    print('Shadow engineering check:', checked['fills'], 'simulated fills; net', checked['net_usd'])
    print('This does not establish profitability. Existing $250 risk, $1,000 daily loss, 3 attempts/2 losses remain.')
    if confirm('Type '+phrase+': ').strip() != phrase:
        raise PracticeFault('Exact combined preview approval not supplied')
    if read_json(manifest_path)[0] != manifest or preview['plan']['source_sha256'] != source_hashes():
        raise PracticeFault('Local manifest or implementation changed during approval')
    if validate_shadow_result(root,shadow_path,contract_id=policy.contract_id) != checked:
        raise PracticeFault('Shadow changed during approval')
    updated = {**manifest, 'policy':asdict(replace(policy,approved=True,prior_review_complete=True)),
               'source_sha256':source_hashes(), 'baseline_review':baseline_fingerprint(preflight),
               'expires_at':(clock()+timedelta(hours=1)).isoformat(), 'combined_shadow_review':checked}
    # Preserve earlier manifest as evidence before replacing local permission.
    import uuid
    write_once(folder/('combined-approval-prior-'+uuid.uuid4().hex+'.json'), manifest)
    checkpoint(manifest_path, updated)
    return updated


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--preview',required=True);p.add_argument('--shadow-result',type=Path,required=True)
    a=p.parse_args();approve_preview(Path(__file__).resolve().parents[1],a.preview,a.shadow_result)


if __name__=='__main__':main()

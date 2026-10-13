"""Replay frozen forward decisions on a finalized capture, never re-infer past opinions."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import re
import uuid

from .combined_policy import METHOD, VARIANTS, decide
from .combined_native import simulate
from .learned_data import sha256_file, utc, write_json
from .orderflow_service import WorkspaceRepository, record_availability, MAX_READ, MAX_FILE
from .research_team_evidence import read_json, revalidate
from .receipt_stream import receipt_path, receipt_sha256, receipt_limit

# These modules never generate a forward decision. Pin their evaluation revision
# separately so a simulation/validation bugfix need not invent new old opinions.
EVALUATION_MODULES = ('combined_native.py', 'combined_replay.py', 'combined_practice_setup.py')


def evaluation_code_hashes():
    return {name:sha256_file(Path(__file__).with_name(name)) for name in EVALUATION_MODULES}


def load_decisions(root, run, capture):
    root, run, capture = Path(root).resolve(), Path(run).resolve(), Path(capture).resolve()
    if (run.parent != root/'reports/combined-shadow' or
            not re.fullmatch(r'combined-\d{8}T\d{6}Z-[a-f0-9]{8}', run.name) or
            capture.parent != root/'reports/orderflow'):
        raise ValueError('Expected local shadow run and orderflow capture')
    plan, plan_hash = read_json(run/'plan.json')
    if plan.get('method') != METHOD or plan.get('orders_enabled') is not False:
        raise ValueError('Invalid combined plan')
    expected_code = {p.name: sha256_file(p) for p in Path(__file__).parent.glob('*.py')}
    if (not isinstance(plan.get('code'),dict) or set(plan['code']) != set(expected_code) or
            any(plan['code'][name] != digest for name,digest in expected_code.items()
                if name not in EVALUATION_MODULES)):
        raise ValueError('Combined code differs from complete frozen plan')
    for name, digest in plan['code'].items():
        if Path(name).name != name or (name not in EVALUATION_MODULES and sha256_file(Path(__file__).with_name(name)) != digest):
            raise ValueError('Combined code differs from frozen plan')
    documents = []
    for folder in sorted(run.iterdir()):
        if not folder.is_dir() or not re.fullmatch('[a-f0-9]{32}', folder.name):
            continue
        path = folder/'decisions.json'
        if not path.exists():
            continue
        doc, digest = read_json(path)
        if doc.get('source', {}).get('run_id') != capture.name:
            continue
        if len(documents) >= 1500:
            raise ValueError('Shadow decision bound')
        team_id = doc['team_run']
        if not re.fullmatch(r'team-\d{8}T\d{6}Z-[a-f0-9]{8}', team_id):
            raise ValueError('Invalid team identity')
        team = root/'reports/research-team'/team_id
        packet, packet_hash = read_json(team/'packet.json', 128000)
        status, status_hash = read_json(team/'status.json', 256000)
        if (packet_hash != doc['packet_sha256'] or status_hash != doc['team_status_sha256'] or
                doc['orders_enabled'] is not False or doc['method'] != METHOD or
                doc['run_id'] != run.name or doc['cycle_id'] != folder.name or
                packet.get('combined_id') != folder.name or packet['market']['source'] != doc['source'] or
                packet['source_hashes'].get(str(run/'plan.json')) != plan_hash):
            raise ValueError('Decision/team binding mismatch')
        revalidate(packet)
        forecast = read_json(folder/'forecast.json')[0] if (folder/'forecast.json').exists() else {'status':'unavailable'}
        manager = status.get('proposal') or {}
        expected = [decide(packet, forecast, manager, utc(doc['at']), v) for v in VARIANTS]
        if status.get('status') != 'completed':
            expected = [{**d, 'status':'rejected', 'reason':'QWEN_CYCLE_INCOMPLETE'} for d in expected]
        if expected != doc['decisions']:
            raise ValueError('Decision cannot be reproduced from frozen evidence')
        documents.append((doc, str(path), digest))
    if not documents:
        raise ValueError('No frozen forward decisions for this capture')
    return documents, plan_hash


def replay(root, run, capture, *, backend=simulate):
    root, run, capture = Path(root).resolve(), Path(run).resolve(), Path(capture).resolve()
    if run.parent != root/'reports/combined-shadow' or capture.parent != root/'reports/orderflow':
        raise ValueError('Replay outside local research folders')
    out = run/('replay-'+uuid.uuid4().hex); out.mkdir(exist_ok=False)
    engines = {}
    try:
        evaluator_hashes = evaluation_code_hashes()
        docs, plan_hash = load_decisions(root, run, capture)
        plan, checked_hash = read_json(run/'plan.json')
        if checked_hash != plan_hash: raise ValueError('Plan changed before replay')
        continuation = plan.get('empty_run_continuation')
        risk_start = None
        if continuation:
            from .combined_continuation import empty_continuation
            expected = empty_continuation(root, continuation['previous_run'], now=utc(docs[0][0]['at']))
            if expected != continuation: raise ValueError('Continuation evidence changed')
            risk_start = continuation['risk_window_start']
        decisions = [d for doc, _, _ in docs for d in doc['decisions']]
        final, final_hash = read_json(capture/'FINAL.json')
        receipt = receipt_path(capture)
        receipt_hash = receipt_sha256(capture)
        if (final.get('broker_orders_enabled') is not False or
                final.get('receipts_sha256') != receipt_hash or receipt.stat().st_size > receipt_limit(capture)):
            raise ValueError('Finalized market-only capture required')
        earliest = min(utc(doc['at']) for doc, _, _ in docs)
        prefixes = {doc['source']['prefix_bytes']: doc['source']['receipt_sha256'] for doc, _, _ in docs}
        if any(prefixes[doc['source']['prefix_bytes']] != doc['source']['receipt_sha256'] for doc, _, _ in docs):
            raise ValueError('Conflicting forward prefix hashes')
        seen = set()
        quotes = []
        quote_count = 0
        class Observer:
            def reset(self):
                seen.clear()
                quotes.clear()
            def capture(self, engine, row, source):
                nonlocal quote_count
                size = source['prefix_bytes']
                if size in prefixes:
                    if prefixes[size] != source['receipt_sha256']:
                        raise ValueError('Forward source prefix changed')
                    if any(record_availability(row) > utc(doc['at']) for doc,_,_ in docs
                           if doc['source']['prefix_bytes'] == size):
                        raise ValueError('Forward prefix was not available at decision time')
                    seen.add(size)
                if row.get('kind') != 'quote':
                    return
                at = record_availability(row)
                if at < earliest:
                    return
                # No inferred quote-side freshness or silently dropped stale quotes.
                keys = ('bid_timestamp','ask_timestamp','bid_received_at','ask_received_at')
                if any(k not in row or not 0 <= (at-utc(row[k])).total_seconds() <= 2 for k in keys):
                    raise ValueError('Post-decision quote-side freshness unavailable')
                if len(quotes) >= 250000:
                    raise ValueError('Quote bound')
                quotes.append({'available_at': at.isoformat(), 'bid': row['bid'], 'ask': row['ask']})
                quote_count += 1
        repo = WorkspaceRepository(root/'reports', receipt_observer=Observer())
        for _ in range(receipt_limit(capture)//MAX_READ+2):
            document = repo.document(capture.name)
            if document['status'] == 'invalid':
                raise ValueError('Shared receipt replay rejected capture')
            if backend is simulate and quotes:
                for variant in VARIANTS:
                    if variant not in engines:
                        engines[variant] = simulate(document['source']['contract_id'], quotes, decisions, variant,
                                                    streaming=True, risk_window_start=risk_start)
                    else:
                        engines[variant].push(quotes)
                quotes.clear()
            if document['source'].get('complete_read'):
                break
        else:
            raise ValueError('Capture read bound')
        if (seen != set(prefixes) or document['source'].get('integrity') != 'finalized_bytes_verified' or
                any(doc['contract_id'] != document['source']['contract_id'] or
                    doc['source']['connection_id'] != document['source']['connection_id'] for doc, _, _ in docs)):
            raise ValueError('Forward/capture identity mismatch')
        write_json(out/'plan.json', {'method': METHOD, 'orders_enabled':False,
            'evaluation_code_sha256':evaluator_hashes,
            'combined_plan_sha256':plan_hash, 'final_sha256': final_hash, 'receipt_sha256':receipt_hash,
            'decision_hashes':{path:digest for _,path,digest in docs}, 'quote_count':quote_count,
            'retained_decisions':decisions, 'evaluation':'forward_decisions_later_native_quote_replay'})
        if backend is simulate:
            if len(engines) != len(VARIANTS): raise ValueError('No post-decision quote evidence')
            results = [engines[v].snapshot() for v in VARIANTS]
        else:
            results = [backend(document['source']['contract_id'], quotes, decisions, v) for v in VARIANTS]
        if receipt_sha256(capture) != receipt_hash or sha256_file(capture/'FINAL.json') != final_hash:
            raise ValueError('Capture changed during native replay')
        later, later_plan = load_decisions(root, run, capture)
        if later_plan != plan_hash or [(p,h) for _,p,h in later] != [(p,h) for _,p,h in docs]:
            raise ValueError('Forward decision set changed during replay')
        if read_json(out/'plan.json')[0]['evaluation_code_sha256'] != evaluation_code_hashes():
            raise ValueError('Evaluation implementation changed during replay')
        write_json(out/'result.json', {'method':METHOD, 'status':'completed', 'orders_enabled':False,
            'replay_plan_sha256':sha256_file(out/'plan.json'),
            'results':results, 'at':datetime.now(timezone.utc).isoformat(),
            'independent_evidence_added':False, 'practice_activation_allowed':False})
        from .research_team import atomic_status
        status_path=root/'reports/combined-shadow/status.json'
        if status_path.exists():
            current,_=read_json(status_path)
            if current.get('run_id')==run.name and current.get('source',{}).get('run_id')==capture.name:
                current['nautilus']={'status':'completed','result_path':str(out/'result.json'),
                    'results':[{k:r[k] for k in ('variant','net_usd','attempts','losses','censored')} for r in results]}
                atomic_status(status_path,current)
    except Exception as exc:
        write_json(out/'failure.json', {'status':'failed', 'error_type':type(exc).__name__,
                                      'orders_enabled':False})
        raise
    finally:
        for engine in engines.values(): engine.close()
    return out


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', required=True, type=Path);p.add_argument('--capture',required=True,type=Path)
    a=p.parse_args();print(replay(Path(__file__).resolve().parents[1],a.run,a.capture))


if __name__=='__main__':main()

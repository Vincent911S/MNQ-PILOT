"""Replay a stopped forward run with identical receipt/processing-time gates.

This reproduces paper evidence, not a new independent forward observation.
"""
import argparse
import hashlib
import json
from pathlib import Path

from .domain import Config
from .forward_paper import ForwardStudy, VERSION, file_digest
from .market_data import TradeEvent
from .research_strategies import Variant
from .sessions import paper_config
from .strategy_search import write_once


def replay(path):
    path = Path(path)
    if not (path/'STOPPED.json').is_file() or not (path/'FINAL.json').is_file():
        raise ValueError('Replay requires a finalized run, not a live or crashed file')
    plan = json.loads((path/'plan.json').read_text())
    original = json.loads((path/'FINAL.json').read_text())
    if plan['version'] != VERSION:
        raise ValueError('Forward schema mismatch')
    if file_digest(path/'inputs.jsonl') != original['inputs_sha256']:
        raise ValueError('Forward input ledger changed')
    for name, digest in plan['code_sha256'].items():
        if Path(name).name != name or not name.endswith('.py'):
            raise ValueError('Invalid source manifest name')
        if hashlib.sha256((Path(__file__).parent/name).read_bytes()).hexdigest() != digest:
            raise ValueError('Replay needs the matching recorded source version')
    cfg = paper_config(Config(**{k: v for k, v in plan['settings'].items()
                                if k in Config.__dataclass_fields__}), plan['settings']['paper_session'], 'scalp')
    cfg.validate()
    specs = tuple(Variant(**s) for s in plan['candidates'])
    contract = json.loads((path/'contract.json').read_text())['id']
    study = ForwardStudy(cfg, specs, contract, plan['created_at'])
    try:
        if original['calendar_digest'] != study.calendar.digest:
            raise ValueError('Calendar evidence changed; matching calendar required')
        with (path/'inputs.jsonl').open(encoding='utf-8') as ledger:
            for line in ledger:
                row = json.loads(line)
                if row['kind'] == 'boundary':
                    study.boundary(row['reason'], row['at'])
                elif row['kind'] == 'trade':
                    value = dict(row['event'])
                    value.pop('event_id')
                    study.accept(TradeEvent(**value), row['processed_at'])
                else:
                    raise ValueError('Unknown forward input record')
        result = study.report(final=True)
        result['stop_reason'] = original['stop_reason']
        result['inputs_sha256'] = original['inputs_sha256']
        return result
    finally:
        study.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run', type=Path)
    args = parser.parse_args()
    result = replay(args.run)
    write_once(args.run/'REPLAY.json', result)
    print('Replay saved. This does not add an independent observation.')


if __name__ == '__main__':
    main()

"""Offline identified-print research; never loads local broker credentials."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilot.domain import Config
from pilot.research_evidence import EvidenceStore
from pilot.research_platform import ResearchPolicy, run_recording
from pilot.scalps import PROFILES


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('recording', type=Path, help='Export of one identified contract, trade-print CSV')
    parser.add_argument('--store', type=Path, default=Path('data/m6-research.sqlite'))
    parser.add_argument('--report', type=Path, required=True, help='New JSON report; existing files are never overwritten')
    parser.add_argument('--config', type=Path, help='Explicit offline Config JSON; no environment configuration is loaded')
    parser.add_argument('--session', choices=['ny', 'all', 'asia', 'london'], default='ny')
    parser.add_argument('--strategy', choices=['continuation', 'scalp', 'mixed'], default='continuation')
    parser.add_argument('--profile', choices=sorted(PROFILES), default='baseline')
    parser.add_argument('--horizon-seconds', type=int, default=3600)
    args = parser.parse_args()
    paths = [args.recording.resolve(), args.store.resolve(), args.report.resolve()]
    if len(set(paths)) != len(paths) or args.report.exists():
        parser.error('Recording, store and new report must be separate; report must not exist')
    cfg = Config.load(args.config) if args.config else Config()
    policy = ResearchPolicy(session=args.session, strategy=args.strategy, scalp_profile=args.profile,
                            horizon_seconds=args.horizon_seconds)
    args.store.parent.mkdir(parents=True, exist_ok=True)
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with EvidenceStore(args.store) as store:
        run_id, report = run_recording(args.recording, store, cfg, policy)
    with args.report.open('x', encoding='utf-8', newline='\n') as output:
        json.dump({'run_id': run_id, **report}, output, indent=2, allow_nan=False)
        output.write('\n')
    print(json.dumps({'run_id': run_id, 'candidates': len(report['candidates']),
                      'independent': report['metrics']['research_independent'],
                      'account_valid': report['metrics']['account_simulation']['valid'],
                      'report': str(args.report.resolve())}, indent=2))


if __name__ == '__main__':
    main()

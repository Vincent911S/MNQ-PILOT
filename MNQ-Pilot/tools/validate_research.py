"""Register and evaluate a predeclared walk-forward plan; no model deployment."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pilot.research_evidence import EvidenceStore
from pilot.research_platform import digest, source_manifest, validation_rows
from pilot.research_validation import walk_forward


def validate_report(report, plan, store):
    source = {key: value for key, value in report.items() if key not in ('run_id', 'report_sha256')}
    if digest(source) != report.get('report_sha256'):
        raise ValueError('Research report hash mismatch')
    definition = {'kind': 'walk_forward_v1', 'plan': plan, 'sources': source_manifest(),
                  'input_report_sha256': report['report_sha256']}
    experiment_id = store.register_experiment(definition)
    run_id = store.start_run(experiment_id, {'dataset_sha256': report['dataset_sha256'],
                                             'input_report_sha256': report['report_sha256']})
    try:
        result = walk_forward(validation_rows(report), plan['folds'], plan['holdout_start'],
                              embargo_seconds=plan.get('embargo_seconds', 0),
                              min_samples=plan.get('min_samples', 20))
        store.finish_run(run_id, 'succeeded', result)
        return {'run_id': run_id, 'experiment_id': experiment_id, **result}
    except Exception as exc:
        store.finish_run(run_id, 'failed', {'error_type': type(exc).__name__,
                                          'reason': 'Validation failed; retained for experiment accounting'})
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', type=Path)
    parser.add_argument('--plan', required=True, type=Path)
    parser.add_argument('--store', type=Path, default=Path('data/m6-research.sqlite'))
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    paths = [p.resolve() for p in (args.report, args.plan, args.store, args.output)]
    if len(set(paths)) != len(paths) or args.output.exists():
        parser.error('Inputs/store/new output must be separate; output must not exist')
    report = json.loads(args.report.read_text(encoding='utf-8'))
    plan = json.loads(args.plan.read_text(encoding='utf-8'))
    args.store.parent.mkdir(parents=True, exist_ok=True)
    with EvidenceStore(args.store) as store:
        result = validate_report(report, plan, store)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open('x', encoding='utf-8', newline='\n') as output:
        json.dump(result, output, indent=2, allow_nan=False)
        output.write('\n')
    print(json.dumps({'run_id': result['run_id'], 'folds': len(result['folds']),
                      'status': result['status']}))


if __name__ == '__main__':
    main()

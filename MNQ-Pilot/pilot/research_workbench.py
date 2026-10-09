"""Guided local console for existing offline research operations.

This module never collects data, opens a provider connection, or arms execution.
"""
from __future__ import annotations

from pathlib import Path

from . import chart_reference_import, confluence_pipeline, confluence_shadow
from .orderflow_service import RUN, WorkspaceRepository


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / 'reports'


def archives(reports=REPORTS):
    folder = Path(reports) / 'orderflow'
    if not folder.is_dir() or folder.is_symlink():
        return []
    result = []
    for path in folder.iterdir():
        if not (path.is_dir() and confluence_pipeline.SOURCE.fullmatch(path.name)
                and path.name.startswith('orderflow-')):
            continue
        try:
            confluence_pipeline._no_links(path)
            confluence_pipeline._no_links(path / 'FINAL.json')
        except confluence_pipeline.PipelineError:
            continue
        if (path / 'FINAL.json').is_file():
            result.append(path)
    return sorted(result, key=lambda p: p.name)


def select_archives(answer, available):
    parts = [part.strip() for part in answer.split(',')]
    if not parts or any(not part.isdecimal() for part in parts):
        raise ValueError('Enter explicit comma-separated archive numbers')
    indexes = [int(part) for part in parts]
    if len(indexes) != len(set(indexes)) or not 1 <= len(indexes) <= confluence_pipeline.MAX_SOURCES:
        raise ValueError('Archive selection is empty, duplicate, or exceeds the source limit')
    if any(index < 1 or index > len(available) for index in indexes):
        raise ValueError('Archive number is outside the displayed list')
    return [available[index - 1] for index in indexes]


def _ask(label, read):
    value = read(label).strip()
    if not value:
        raise ValueError(f'{label.strip()} is required')
    return value


def _research(read, write, reports):
    available = archives(reports)
    if not available:
        write('No finalized orderflow archives found. Prior evidence was not changed.')
        return 1
    write('Finalized orderflow archives:')
    for number, folder in enumerate(available, 1):
        write(f'{number}. {folder.name}')
    selected = select_archives(_ask('Select archive numbers, comma-separated: ', read), available)
    write('Selected: ' + ', '.join(p.name for p in selected))
    action = _ask('A = audit only; R = run offline campaign: ', read).lower()
    if action == 'a':
        result = confluence_pipeline.audit_sources(selected, allow_practice=False)
        write(f"Audit: {result['status']}; blockers: {result.get('blockers', [])}")
        return 0 if result['status'] != 'invalid' else 1
    if action != 'r':
        raise ValueError('Choose A or R')
    write('Frozen research defaults: $0.75 commission and $0.50 slippage per side per MNQ; '
          '500 trials; at least 15 distinct labeled sessions. No execution or promotion.')
    result = confluence_pipeline.run_campaign(
        selected, commission_per_side_usd=0.75, slippage_per_side_usd=0.50,
        max_trials=500, allow_practice=False, reports_root=reports)
    write(f"Campaign {result['campaign_id']}: {result['status']}; blockers: {result.get('blockers', [])}")
    return 0 if result['status'] not in ('failed', 'invalid', 'blocked') else 1


def reference_arguments(read):
    fields = (
        ('input', 'Local TradingView CSV path'),
        ('contract-id', 'Exact contract ID'),
        ('source-symbol', 'TradingView source symbol'),
        ('settings-id', 'Study settings ID'),
        ('settings', 'Exact study inputs and band settings'),
        ('anchor', 'Exact VWAP anchor'),
        ('interval-seconds', 'Source interval in seconds'),
        ('captured-at', 'Export capture time with UTC offset'),
        ('timestamp-column', 'CSV timestamp column'),
        ('value-column', 'CSV VWAP value column'),
    )
    args = []
    for flag, label in fields:
        args.extend((f'--{flag}', _ask(f'{label}: ', read)))
    for flag, label in (('upper-column', 'CSV upper band column (blank if absent)'),
                        ('lower-column', 'CSV lower band column (blank if absent)')):
        value = read(f'{label}: ').strip()
        if value:
            args.extend((f'--{flag}', value))
    return args


def _shadow(read, write):
    model = Path(_ask('Existing frozen model JSON path: ', read))
    run_id = _ask('Exact existing market run ID: ', read)
    if not model.is_file() or model.is_symlink():
        raise ValueError('Frozen model file does not exist or is linked')
    confluence_pipeline._no_links(model)
    if not RUN.fullmatch(run_id):
        raise ValueError('Run ID does not match a recognized market run')
    if run_id not in {path.name for path, _ in WorkspaceRepository(REPORTS).runs()}:
        raise ValueError('Exact market run ID was not found')
    output = confluence_shadow.run_shadow(ROOT, model, run_id=run_id, seconds=300)
    write(f'Shadow evidence saved: {output}; no broker orders')
    return 0


def run(read=input, write=print, reports=REPORTS):
    write('Local research workbench. No credentials, network collection, broker orders, or model promotion.')
    write('1. Audit or analyze explicitly selected finalized orderflow archives')
    write('2. Import a user-exported TradingView VWAP CSV')
    write('3. Observe an explicitly selected frozen model on an exact market run for 5 minutes')
    write('Q. Quit')
    try:
        choice = _ask('Choice: ', read).lower()
        if choice == '1':
            return _research(read, write, Path(reports))
        if choice == '2':
            try:
                return chart_reference_import.main(reference_arguments(read))
            except SystemExit as exc:
                write(f'Import rejected: invalid importer arguments (exit {exc.code})')
                return 1
        if choice == '3':
            return _shadow(read, write)
        if choice == 'q':
            return 0
        raise ValueError('Choose 1, 2, 3, or Q')
    except (ValueError, OSError, confluence_pipeline.PipelineError) as exc:
        write(f'Operation rejected: {exc}')
        return 1


if __name__ == '__main__':
    raise SystemExit(run())

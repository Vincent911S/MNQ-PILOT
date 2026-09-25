"""Offline-only replay of a validated, bounded depth evidence capture.

The hash-bound second read prevents applying bytes other than those accepted by
the existing strict analyzer. This module never authenticates or changes files.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
from datetime import datetime
from decimal import Decimal
from enum import Enum
import hashlib
import json
from pathlib import Path
from typing import TYPE_CHECKING

from .depth_contracts import DepthEnvelope
from .depth_semantics import MAX_FILE_BYTES, SemanticsError, analyze_capture
from .order_flow import BookOrderFlowMetrics, book_order_flow_metrics

if TYPE_CHECKING:
    from .empirical_depth import EmpiricalDepthEvidence
    from .projectx_depth import ProjectXDepthView


def validated_rows(path):
    """Parse a hash-bound byte snapshot after strict capture validation."""
    report = analyze_capture(path)
    try:
        with Path(path).open('rb') as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
    except OSError:
        raise SemanticsError('capture_read_failed') from None
    if len(raw) > MAX_FILE_BYTES:
        raise SemanticsError('file_limit')
    if hashlib.sha256(raw).hexdigest() != report.capture_sha256:
        raise SemanticsError('capture_changed_during_validation')
    return report, tuple(json.loads(line) for line in raw.splitlines())


def envelope_for(row):
    return DepthEnvelope(
        provider=row['provider'], contract_id=row['contract']['id'],
        connection_id=row['connection_id'], epoch_id=row['run_id'],
        event_time=datetime.fromisoformat(row['payload']['timestamp'].replace('Z', '+00:00')),
        received_at=datetime.fromisoformat(row['received_at'].replace('Z', '+00:00')),
        receipt_sequence=row['receipt_sequence'],
    )


def _json_value(value):
    if isinstance(value, (datetime, Decimal)):
        return value.isoformat() if isinstance(value, datetime) else str(value)
    if isinstance(value, Enum):
        return value.value
    raise TypeError('unsupported_report_value')


@dataclass(frozen=True)
class DepthReplayReport:
    capture_sha256: str
    observations: int
    adapter_view: ProjectXDepthView
    book_metrics: BookOrderFlowMetrics | None
    empirical_evidence: EmpiricalDepthEvidence | None = None
    empirical_book_metrics: BookOrderFlowMetrics | None = None
    schema_version: int = 1
    ready: bool = False
    scope: str = 'offline_observed_candidate_not_production_book'

    def to_dict(self):
        return asdict(self)


def replay_depth_capture(path, *, empirical=False):
    if type(empirical) is not bool:
        raise ValueError('empirical must be a bool')
    from .projectx_depth import ProjectXDepthAdapter

    report, rows = validated_rows(path)
    meta = rows[0]
    empirical_view = None
    if empirical:
        from .empirical_depth import EmpiricalDepthObserver
        observer = EmpiricalDepthObserver(
            meta['contract']['id'], meta['connection_id'], meta['run_id'],
            tick_size=Decimal(str(meta['contract']['tick_size'])),
            entitlement_evidence_id='capture_sha256:' + report.capture_sha256,
        )
        for row in rows[1:-1]:
            empirical_view = observer.apply(
                row['payload'], envelope_for(row), row['subscription_phase'])
        view = empirical_view.adapter_view
    else:
        adapter = ProjectXDepthAdapter(
            meta['contract']['id'], meta['connection_id'], meta['run_id'],
            tick_size=Decimal(str(meta['contract']['tick_size'])),
            entitlement_evidence_id='capture_sha256:' + report.capture_sha256,
        )
        for row in rows[1:-1]:
            adapter.apply(row['payload'], envelope_for(row), row['subscription_phase'])
        view = adapter.view()
    metrics = None
    if view.snapshot is not None:
        metrics = book_order_flow_metrics(
            view.snapshot, view.capability_evidence,
            now=view.last_envelope.received_at, max_age_seconds=10,
        )
    return DepthReplayReport(
        report.capture_sha256, report.observations, view, metrics,
        empirical_evidence=(empirical_view.evidence if empirical_view else None),
        empirical_book_metrics=(empirical_view.book_metrics if empirical_view else None),
    )


def main(argv=None):
    parser = argparse.ArgumentParser(description='Replay sanitized depth evidence offline')
    parser.add_argument('--capture', required=True)
    parser.add_argument(
        '--empirical', action='store_true',
        help='also calculate explicitly provider-unverified shadow/research observations',
    )
    args = parser.parse_args(argv)
    try:
        result = replay_depth_capture(args.capture, empirical=args.empirical)
        print(json.dumps({'ok': True, 'report': result.to_dict()}, default=_json_value, sort_keys=True))
        return 0
    except SemanticsError as error:
        print(json.dumps({'ok': False, 'reason': str(error)}))
    except Exception:
        print(json.dumps({'ok': False, 'reason': 'replay_failed'}))
    return 2


if __name__ == '__main__':
    raise SystemExit(main())

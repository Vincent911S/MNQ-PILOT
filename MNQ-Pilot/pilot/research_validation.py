"""Leakage-aware offline validation for candidate outcome research.

The reports describe independent candidate outcome distributions.  They do not
represent account equity, drawdown, deployable capacity, or promotion approval.
"""

from __future__ import annotations

import json
import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Callable, Iterable, Mapping, Sequence

from . import research
from .research_evidence import EvidenceStore, canonical_json


class ValidationError(ValueError):
    """Raised when a validation input or temporal split is unsafe."""


@dataclass(frozen=True)
class FoldBoundaries:
    """Half-open chronological boundaries for one walk-forward fold."""

    name: str
    train_start: datetime
    train_end: datetime
    validation_start: datetime
    validation_end: datetime
    test_start: datetime
    test_end: datetime


def _time(value: Any, field: str) -> datetime:
    if isinstance(value, str):
        try:
            value = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValidationError(f"{field} must be an ISO timestamp") from exc
    if not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None:
        raise ValidationError(f"{field} must be a timezone-aware datetime")
    return value.astimezone(timezone.utc)


def _fold(value: FoldBoundaries | Mapping[str, Any], index: int) -> FoldBoundaries:
    if isinstance(value, FoldBoundaries):
        source = value.__dict__
    elif isinstance(value, Mapping):
        source = value
    else:
        raise ValidationError("folds must contain FoldBoundaries or mappings")
    try:
        return FoldBoundaries(
            name=str(source.get("name", f"fold-{index}")),
            train_start=_time(source["train_start"], "train_start"),
            train_end=_time(source["train_end"], "train_end"),
            validation_start=_time(source["validation_start"], "validation_start"),
            validation_end=_time(source["validation_end"], "validation_end"),
            test_start=_time(source["test_start"], "test_start"),
            test_end=_time(source["test_end"], "test_end"),
        )
    except KeyError as exc:
        raise ValidationError(f"fold is missing {exc.args[0]}") from exc


def _validate_fold(fold: FoldBoundaries, holdout_start: datetime) -> None:
    if not (
        fold.train_start < fold.train_end
        <= fold.validation_start < fold.validation_end
        <= fold.test_start < fold.test_end
    ):
        raise ValidationError(
            f"{fold.name} train, validation, and test boundaries must be strictly disjoint and chronological"
        )
    if fold.test_end > holdout_start:
        raise ValidationError(f"{fold.name} reaches the frozen final holdout")


EXCLUDED_STATUSES = {"censored", "unfilled", "candidate_rejected", "portfolio_excluded"}


def _prepare_row(row: Mapping[str, Any]) -> dict[str, Any] | None:
    candidate_id = row.get("candidate_id")
    if not isinstance(candidate_id, str) or not candidate_id:
        raise ValidationError("candidate_id must be a non-empty string")
    observed_at = _time(row.get("observed_at"), "observed_at")
    outcome_end = _time(row.get("outcome_end"), "outcome_end")
    if outcome_end < observed_at:
        raise ValidationError(f"{candidate_id} outcome ends before observation")
    status = row.get("status", "closed")
    if status in EXCLUDED_STATUSES:
        return None
    if status != "closed":
        raise ValidationError(f"{candidate_id} has an unknown or incomplete outcome status")
    features = row.get("features")
    if not isinstance(features, (list, tuple)) or len(features) != len(research.FEATURES):
        raise ValidationError(f"{candidate_id} has malformed features")
    try:
        feature_values = [float(value) for value in features]
        net = float(row["net"])
        r_multiple = float(row["r_multiple"])
    except (KeyError, TypeError, ValueError) as exc:
        raise ValidationError(f"{candidate_id} has malformed outcome values") from exc
    if not all(math.isfinite(value) for value in (*feature_values, net, r_multiple)):
        raise ValidationError(f"{candidate_id} contains a nonfinite value")
    return {
        "candidate_id": candidate_id,
        "observed_at": observed_at,
        "outcome_end": outcome_end,
        "features": feature_values,
        "net": net,
        "r_multiple": r_multiple,
        "status": "closed",
    }


def _distribution(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    gains = sum(max(0.0, float(row["net"])) for row in rows)
    losses = -sum(min(0.0, float(row["net"])) for row in rows)
    return {
        "evaluation_unit": "independent_candidate_outcomes",
        "dependent_samples": True,
        "sample_dependence": "potentially_dependent_overlapping_candidates",
        "sample_size": len(rows),
        "positive_rate": statistics.mean(float(row["net"]) > 0 for row in rows),
        "mean_net": statistics.mean(float(row["net"]) for row in rows),
        "mean_r_multiple": statistics.mean(float(row["r_multiple"]) for row in rows),
        "profit_factor": gains / losses if losses else None,
    }


def _select_threshold(
    rows: Sequence[Mapping[str, Any]], probabilities: Sequence[float], min_samples: int
) -> float:
    choices = []
    for threshold in (0.45, 0.50, 0.55, 0.60, 0.65, 0.70):
        selected = [row for row, probability in zip(rows, probabilities) if probability >= threshold]
        if len(selected) >= min_samples:
            choices.append((statistics.mean(float(row["net"]) for row in selected), threshold))
    if not choices:
        raise ValidationError("too few validation outcomes support a threshold")
    return max(choices)[1]


def _validate_model(model: Mapping[str, Any], threshold: float) -> dict[str, Any]:
    try:
        frozen = json.loads(canonical_json(model))
        values = [
            *frozen["weights"],
            *frozen["means"],
            *frozen["scales"],
            float(threshold),
        ]
    except (KeyError, TypeError, ValueError) as exc:
        raise ValidationError("model or threshold is malformed") from exc
    size = len(research.FEATURES)
    if (
        frozen.get("features") != research.FEATURES
        or len(frozen["weights"]) != size + 1
        or len(frozen["means"]) != size
        or len(frozen["scales"]) != size
        or not all(math.isfinite(float(value)) for value in values)
        or any(float(value) <= 0 for value in frozen["scales"])
        or not 0 <= float(threshold) <= 1
    ):
        raise ValidationError("model or threshold is malformed")
    return frozen


def walk_forward(
    rows: Iterable[Mapping[str, Any]],
    folds: Iterable[FoldBoundaries | Mapping[str, Any]],
    holdout_start: datetime | str,
    *,
    embargo_seconds: float = 0,
    min_samples: int = 20,
) -> dict[str, Any]:
    """Evaluate chronological folds without reading final-holdout labels.

    Rows are assigned by observation time.  A prior-partition outcome is purged
    when its complete horizon reaches the next partition.  The embargo excludes
    observations immediately after the preceding partition's nominal end.
    """

    holdout = _time(holdout_start, "holdout_start")
    if not math.isfinite(float(embargo_seconds)) or embargo_seconds < 0:
        raise ValidationError("embargo_seconds must be finite and nonnegative")
    if not isinstance(min_samples, int) or min_samples < 2:
        raise ValidationError("min_samples must be an integer of at least two")
    parsed_folds = [_fold(value, index) for index, value in enumerate(folds)]
    if not parsed_folds:
        raise ValidationError("at least one fold is required")
    for fold in parsed_folds:
        _validate_fold(fold, holdout)
    test_windows = sorted((fold.test_start, fold.test_end, fold.name) for fold in parsed_folds)
    for previous, current in zip(test_windows, test_windows[1:]):
        if current[0] < previous[1]:
            raise ValidationError(
                f"test windows overlap between {previous[2]} and {current[2]}"
            )

    # Inspect only observation timestamps before deciding whether a row belongs
    # to development.  Final-holdout outcomes and features remain unread here.
    development = []
    excluded_status_counts = {status: 0 for status in sorted(EXCLUDED_STATUSES)}
    seen = set()
    for raw in rows:
        observed_at = _time(raw.get("observed_at"), "observed_at")
        if observed_at >= holdout:
            continue
        candidate_id = raw.get("candidate_id")
        if candidate_id in seen:
            raise ValidationError("candidate IDs must be unique")
        seen.add(candidate_id)
        prepared = _prepare_row(raw)
        if prepared is None:
            status = str(raw.get("status"))
            excluded_status_counts[status] += 1
            continue
        development.append(prepared)

    embargo = timedelta(seconds=float(embargo_seconds))
    reports = []
    for fold in parsed_folds:
        train = [
            row
            for row in development
            if fold.train_start <= row["observed_at"] < fold.train_end
            and row["outcome_end"] < fold.train_end
        ]
        validation_floor = max(fold.validation_start, fold.train_end + embargo)
        validation = [
            row
            for row in development
            if validation_floor <= row["observed_at"] < fold.validation_end
            and row["outcome_end"] < fold.validation_end
        ]
        test_floor = max(fold.test_start, fold.validation_end + embargo)
        test = [
            row
            for row in development
            if test_floor <= row["observed_at"] < fold.test_end
            and row["outcome_end"] < fold.test_end
            and row["outcome_end"] < holdout
        ]
        if min(len(train), len(validation), len(test)) < min_samples:
            raise ValidationError(
                f"{fold.name} needs at least {min_samples} outcomes in each purged partition"
            )
        if len({row["net"] > 0 for row in train}) < 2:
            raise ValidationError(f"{fold.name} training outcomes require both classes")
        try:
            model = research.fit(train)
            validation_probabilities = [research.predict(model, row["features"]) for row in validation]
        except Exception as exc:
            raise ValidationError(f"{fold.name} model fit failed: {exc}") from exc
        if not all(math.isfinite(value) for value in validation_probabilities):
            raise ValidationError(f"{fold.name} produced a nonfinite validation prediction")
        threshold = _select_threshold(validation, validation_probabilities, min_samples)
        test_probabilities = [research.predict(model, row["features"]) for row in test]
        if not all(math.isfinite(value) for value in test_probabilities):
            raise ValidationError(f"{fold.name} produced a nonfinite test prediction")
        selected = [
            row for row, probability in zip(test, test_probabilities) if probability >= threshold
        ]
        if len(selected) < min_samples:
            raise ValidationError(
                f"{fold.name} has insufficient test support at its selected threshold"
            )
        reports.append(
            {
                "name": fold.name,
                "threshold": threshold,
                "model": model,
                "partition_counts": {
                    "train": len(train),
                    "validation": len(validation),
                    "test": len(test),
                    "selected_test": len(selected),
                },
                "purged_or_embargoed": {
                    "train": sum(fold.train_start <= r["observed_at"] < fold.train_end for r in development)-len(train),
                    "validation": sum(fold.validation_start <= r["observed_at"] < fold.validation_end for r in development)-len(validation),
                    "test": sum(fold.test_start <= r["observed_at"] < fold.test_end for r in development)-len(test),
                },
                "test_all": _distribution(test),
                "test_selected": _distribution(selected),
            }
        )
    return {
        "status": "research_evidence_only_no_promotion",
        "evaluation_unit": "independent_candidate_outcomes",
        "holdout_start": holdout.isoformat(),
        "embargo_seconds": float(embargo_seconds),
        "excluded_outcomes": excluded_status_counts,
        "folds": reports,
        "limitations": [
            "Independent candidate outcomes are not account equity or drawdown.",
            "This function cannot guarantee a holdout is unused outside its evidence store.",
            "No result authorizes production promotion.",
        ],
    }


def evaluate_final_holdout(
    store: EvidenceStore,
    holdout_name: str,
    experiment_id: str,
    model: Mapping[str, Any],
    threshold: float,
    rows_loader: Callable[[Mapping[str, Any]], Iterable[Mapping[str, Any]]],
    *,
    min_samples: int = 20,
) -> dict[str, Any]:
    """Consume and evaluate a frozen holdout exactly once in this store.

    The model and threshold are validated and copied before the registry is
    consumed and before ``rows_loader`` is invoked.  The registry does not claim
    a global guarantee about copies of the same external data.
    """

    if not isinstance(min_samples, int) or min_samples < 2:
        raise ValidationError("min_samples must be an integer of at least two")
    supplied_model = _validate_model(model, threshold)
    supplied_threshold = float(threshold)
    definition = store.consume_holdout(
        holdout_name,
        experiment_id,
        expected_model=supplied_model,
        expected_threshold=supplied_threshold,
    )
    run_id = store.start_run(
        experiment_id,
        {
            "evaluation": "final_holdout",
            "holdout_name": holdout_name,
            "dataset_sha256": definition["dataset_sha256"],
            "start": definition["start"],
            "end": definition["end"],
        },
    )
    try:
        frozen_model = _validate_model(definition["model"], float(definition["threshold"]))
        frozen_threshold = float(definition["threshold"])
        try:
            start = _time(definition["start"], "holdout start")
            end = _time(definition["end"], "holdout end")
        except KeyError as exc:
            raise ValidationError("holdout definition requires start and end") from exc
        if start >= end:
            raise ValidationError("holdout interval must be nonempty")
        prepared = []
        excluded_status_counts = {status: 0 for status in sorted(EXCLUDED_STATUSES)}
        seen_ids = set()
        for raw in rows_loader(definition):
            candidate_id = raw.get("candidate_id")
            if candidate_id in seen_ids:
                raise ValidationError("candidate IDs must be unique")
            seen_ids.add(candidate_id)
            observed_at = _time(raw.get("observed_at"), "observed_at")
            outcome_end = _time(raw.get("outcome_end"), "outcome_end")
            if not start <= observed_at < end:
                raise ValidationError(
                    "holdout loader returned an observation outside the frozen interval"
                )
            if outcome_end >= end:
                raise ValidationError("holdout outcome reaches beyond the frozen interval")
            value = _prepare_row(raw)
            if value is None:
                excluded_status_counts[str(raw.get("status"))] += 1
            else:
                prepared.append(value)
        if len(prepared) < min_samples:
            raise ValidationError("final holdout has insufficient sample support")
        probabilities = [research.predict(frozen_model, row["features"]) for row in prepared]
        selected = [
            row
            for row, probability in zip(prepared, probabilities)
            if probability >= frozen_threshold
        ]
        if len(selected) < min_samples:
            raise ValidationError("final holdout has insufficient selected sample support")
        report = {
            "run_id": run_id,
            "status": "consumed_final_holdout_research_only_no_promotion",
            "holdout_name": holdout_name,
            "threshold": frozen_threshold,
            "dataset_sha256": definition["dataset_sha256"],
            "excluded_outcomes": excluded_status_counts,
            "all_outcomes": _distribution(prepared),
            "selected_outcomes": _distribution(selected),
            "limitations": [
                "The one-time guarantee is scoped to this evidence store, not external data copies.",
                "No result authorizes production promotion.",
            ],
        }
        store.finish_run(run_id, "succeeded", report)
        return report
    except Exception as exc:
        store.finish_run(
            run_id,
            "failed",
            {
                "error_type": type(exc).__name__,
                "reason": "Final holdout evaluation failed; inputs and evidence require review.",
            },
        )
        try:
            exc.run_id = run_id
        except AttributeError:
            pass
        raise


def compare_shadow(
    incumbent: Iterable[Mapping[str, Any]], challenger: Iterable[Mapping[str, Any]]
) -> dict[str, Any]:
    """Compare paired shadow outcomes for the exact same candidate IDs."""

    def indexed(values: Iterable[Mapping[str, Any]], label: str) -> dict[str, dict[str, Any]]:
        result = {}
        for raw in values:
            row = _prepare_row(raw)
            if row is None:
                raise ValidationError(f"{label} shadow comparison requires closed outcomes")
            if row["candidate_id"] in result:
                raise ValidationError(f"duplicate {label} candidate ID")
            result[row["candidate_id"]] = row
        return result

    incumbent_rows = indexed(incumbent, "incumbent")
    challenger_rows = indexed(challenger, "challenger")
    if not incumbent_rows or incumbent_rows.keys() != challenger_rows.keys():
        raise ValidationError("shadow comparison requires identical nonempty candidate ID sets")
    ids = sorted(incumbent_rows)
    for key in ids:
        if (
            incumbent_rows[key]["observed_at"] != challenger_rows[key]["observed_at"]
            or incumbent_rows[key]["features"] != challenger_rows[key]["features"]
        ):
            raise ValidationError(
                "paired shadow candidate IDs must retain the same observation time and features"
            )
    net_deltas = [challenger_rows[key]["net"] - incumbent_rows[key]["net"] for key in ids]
    r_deltas = [
        challenger_rows[key]["r_multiple"] - incumbent_rows[key]["r_multiple"] for key in ids
    ]
    return {
        "status": "paired_shadow_evidence_only_no_promotion",
        "evaluation_unit": "paired_dependent_candidate_outcomes",
        "dependent_samples": True,
        "sample_size": len(ids),
        "mean_net_delta": statistics.mean(net_deltas),
        "mean_r_multiple_delta": statistics.mean(r_deltas),
        "challenger_better_net_count": sum(value > 0 for value in net_deltas),
        "ties_net_count": sum(value == 0 for value in net_deltas),
        "promotion": None,
    }

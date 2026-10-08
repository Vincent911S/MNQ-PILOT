"""Leakage-aware offline confluence search and final shadow-model evaluation."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
from typing import Iterable, Mapping, Sequence

from .confluence_model import (ModelError, predict, train_linear_baseline,
                               train_mlp, validate_model)
from .domain import POINT, stamp, trading_day
# Keep research independent of the engine and all broker transport imports.
def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def source_manifest():
    root = Path(__file__).parent
    return {name: hashlib.sha256((root / name).read_bytes()).hexdigest()
            for name in ("confluence_model.py", "confluence_research.py", "domain.py")}



SCHEMA_VERSION = 1
MAX_RECORDS = 500_000
MAX_FEATURES = 128
MAX_TRIALS = 10_000
MAX_TRAINING_OPERATIONS = 100_000_000
FEATURE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
SOURCE_STATUSES = {"verified", "empirical", "exploratory"}


class ConfluenceResearchError(ValueError):
    """Raised for malformed, unsafe, or leakage-prone research input."""


@dataclass(frozen=True)
class ConfluenceRecord:
    contract_id: str
    connection_id: str
    timestamp: datetime
    available_at: datetime
    label_end: datetime
    features: dict[str, float | None]
    target: float
    provenance: dict
    session: str

    def public(self) -> dict:
        return {"contract_id": self.contract_id, "connection_id": self.connection_id,
                "timestamp": self.timestamp.isoformat(), "available_at": self.available_at.isoformat(),
                "label_end": self.label_end.isoformat(), "features": self.features,
                "target": self.target, "provenance": self.provenance, "session": self.session}


def _finite(value: object, name: str) -> float:
    if type(value) not in (int, float):
        raise ConfluenceResearchError(f"{name} must be a finite number")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ConfluenceResearchError(f"{name} must be a finite number") from exc
    if not math.isfinite(result):
        raise ConfluenceResearchError(f"{name} must be a finite number")
    return result


def _time(value: object, name: str) -> datetime:
    try:
        result = stamp(value)
    except (TypeError, ValueError) as exc:
        raise ConfluenceResearchError(f"{name} must be a timezone-aware ISO timestamp") from exc
    return result


def dataset_digest(observations: Iterable[Mapping[str, object]]) -> str:
    """Digest ordered canonical observation rows; metadata is deliberately excluded."""
    checksum = hashlib.sha256()
    for row in observations:
        try:
            checksum.update((canonical(row) + "\n").encode("utf-8"))
        except (ValueError, TypeError) as exc:
            raise ConfluenceResearchError("dataset values must be finite strict JSON") from exc
    return checksum.hexdigest()


def _json_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ConfluenceResearchError("duplicate JSON object member")
        result[key] = value
    return result


def _reject_constant(value):
    raise ConfluenceResearchError("dataset values must be finite strict JSON")


def load_dataset(path: str | Path) -> tuple[dict, list[ConfluenceRecord], list[str]]:
    """Load and validate the strict JSONL research contract without mutating it."""
    path = Path(path)
    if not path.is_file():
        raise ConfluenceResearchError("input must be an existing regular file")
    raw_rows = []
    try:
        with path.open("r", encoding="utf-8") as source:
            for line_number, line in enumerate(source, 1):
                if not line.strip():
                    continue
                if len(raw_rows) > MAX_RECORDS:
                    raise ConfluenceResearchError(f"input exceeds {MAX_RECORDS:,} observations")
                try:
                    value = json.loads(line, object_pairs_hook=_json_object, parse_constant=_reject_constant)
                except json.JSONDecodeError as exc:
                    raise ConfluenceResearchError(f"line {line_number} is not valid JSON") from exc
                if not isinstance(value, dict):
                    raise ConfluenceResearchError(f"line {line_number} must be an object")
                raw_rows.append(value)
    except UnicodeDecodeError as exc:
        raise ConfluenceResearchError("input must be UTF-8 JSONL") from exc
    if len(raw_rows) < 2:
        raise ConfluenceResearchError("input needs one metadata row and at least one observation")
    metadata, observations = raw_rows[0], raw_rows[1:]
    if metadata.get("record_type") != "metadata" or metadata.get("schema_version") != SCHEMA_VERSION:
        raise ConfluenceResearchError("first nonblank row must be schema-version 1 metadata")
    claimed = metadata.get("dataset_sha256")
    if not isinstance(claimed, str) or not re.fullmatch(r"[0-9a-f]{64}", claimed):
        raise ConfluenceResearchError("metadata dataset_sha256 must be a lowercase SHA-256 digest")
    if dataset_digest(observations) != claimed:
        raise ConfluenceResearchError("metadata dataset_sha256 does not match ordered observations")
    if metadata.get("source_status") not in SOURCE_STATUSES or not isinstance(metadata.get("source"), dict):
        raise ConfluenceResearchError("metadata needs source_status and a source object")

    records, feature_names = [], set()
    previous_key = None
    identities = set()
    session_contracts: dict[str, str] = {}
    for index, row in enumerate(observations, 1):
        if row.get("record_type") != "observation":
            raise ConfluenceResearchError(f"observation {index} has the wrong record_type")
        contract_id, connection_id = row.get("contract_id"), row.get("connection_id")
        if not isinstance(contract_id, str) or not contract_id.strip() or len(contract_id) > 128:
            raise ConfluenceResearchError(f"observation {index} has invalid contract_id")
        if not isinstance(connection_id, str) or not connection_id.strip() or len(connection_id) > 128:
            raise ConfluenceResearchError(f"observation {index} has invalid connection_id")
        event_time = _time(row.get("timestamp"), "timestamp")
        available = _time(row.get("available_at"), "available_at")
        label_end = _time(row.get("label_end"), "label_end")
        if available < event_time:
            raise ConfluenceResearchError(f"observation {index} is available before its event")
        if label_end <= available:
            raise ConfluenceResearchError(f"observation {index} label_end must be after available_at")
        session = trading_day(event_time)
        if trading_day(label_end) != session:
            raise ConfluenceResearchError(f"observation {index} label crosses a futures session")
        key = (available, event_time)
        if previous_key is not None and key < previous_key:
            raise ConfluenceResearchError("observations must be chronological by availability and event time")
        previous_key = key
        identity = (contract_id, connection_id, event_time, available)
        if identity in identities:
            raise ConfluenceResearchError("duplicate observation identity")
        identities.add(identity)
        existing_contract = session_contracts.setdefault(session, contract_id)
        if existing_contract != contract_id:
            raise ConfluenceResearchError(f"mixed contract identity within session {session}")
        features = row.get("features")
        if not isinstance(features, dict) or len(features) > MAX_FEATURES:
            raise ConfluenceResearchError(f"observation {index} features must be a bounded object")
        parsed_features = {}
        for name, value in features.items():
            if not isinstance(name, str) or not FEATURE_NAME.fullmatch(name):
                raise ConfluenceResearchError(f"observation {index} has an invalid feature name")
            parsed_features[name] = None if value is None else _finite(value, f"feature {name}")
            feature_names.add(name)
        provenance = row.get("provenance")
        if not isinstance(provenance, dict) or not provenance:
            raise ConfluenceResearchError(f"observation {index} needs provenance")
        policy = metadata['source'].get('observation_policy')
        if policy is not None and provenance.get('observation_policy') != policy:
            raise ConfluenceResearchError('observation policy differs from dataset metadata')
        records.append(ConfluenceRecord(contract_id, connection_id, event_time, available,
                                        label_end, parsed_features, _finite(row.get("target"), "target"),
                                        json.loads(canonical(provenance)), session))
    if len(feature_names) > MAX_FEATURES:
        raise ConfluenceResearchError(f"dataset exceeds {MAX_FEATURES} distinct features")
    names = sorted(feature_names)
    # An absent member has exactly the same typed meaning as an explicit null.
    records = [ConfluenceRecord(r.contract_id, r.connection_id, r.timestamp, r.available_at,
                                r.label_end, {name: r.features.get(name) for name in names},
                                r.target, r.provenance, r.session) for r in records]
    return json.loads(canonical(metadata)), records, names


def chronological_split(records: Sequence[ConfluenceRecord], minimum_sessions: int) -> dict:
    if type(minimum_sessions) is not int or not 5 <= minimum_sessions <= 10_000:
        raise ConfluenceResearchError("minimum_sessions must be an integer in [5, 10000]")
    sessions = sorted({record.session for record in records})
    if len(sessions) < minimum_sessions:
        return {"status": "insufficient_data", "reason":
                f"need at least {minimum_sessions} distinct futures sessions; found {len(sessions)}",
                "sessions": sessions, "train": [], "validation": [], "holdout": [], "purged": {}}
    train_count = max(3, int(len(sessions) * 0.6))
    holdout_count = max(1, int(len(sessions) * 0.2))
    if train_count + holdout_count >= len(sessions):
        train_count = len(sessions) - holdout_count - 1
    validation_end = len(sessions) - holdout_count
    train_sessions = set(sessions[:train_count])
    validation_sessions = set(sessions[train_count:validation_end])
    holdout_sessions = set(sessions[validation_end:])
    initial_train = [r for r in records if r.session in train_sessions]
    initial_validation = [r for r in records if r.session in validation_sessions]
    holdout = [r for r in records if r.session in holdout_sessions]
    if not initial_train or not initial_validation or not holdout:
        return {"status": "insufficient_data", "reason": "chronological partitions are empty",
                "sessions": sessions, "train": [], "validation": [], "holdout": [], "purged": {}}
    validation_start = min(r.available_at for r in initial_validation)
    holdout_start = min(r.available_at for r in holdout)
    train = [r for r in initial_train if r.label_end < validation_start]
    validation = [r for r in initial_validation if r.label_end < holdout_start]
    return {"status": "ready", "reason": "chronological futures-session split with label-window purge",
            "sessions": sessions, "train": train, "validation": validation, "holdout": holdout,
            "session_dates": {"train": sorted(train_sessions), "validation": sorted(validation_sessions),
                              "holdout": sorted(holdout_sessions)},
            "boundaries": {"validation_first_available_at": validation_start.isoformat(),
                           "holdout_first_available_at": holdout_start.isoformat()},
            "purged": {"train": len(initial_train) - len(train),
                       "validation": len(initial_validation) - len(validation)}}


def _metrics(model: Mapping[str, object], rows: Sequence[ConfluenceRecord], threshold: float,
             round_trip_cost: float) -> dict:
    predictions = [predict(model, row.features) for row in rows]
    directions = [1 if p["probability_up"] >= threshold else
                  -1 if p["probability_up"] <= 1.0 - threshold else 0 for p in predictions]
    active = [(row, prediction, direction) for row, prediction, direction in zip(rows, predictions, directions)
              if direction]
    nets = [row.target * direction * POINT - round_trip_cost for row, _, direction in active]
    grosses = [row.target * direction * POINT for row, _, direction in active]
    errors = [prediction["expected_signed_points"] - row.target for row, prediction in zip(rows, predictions)]
    return {"records": len(rows), "directional_observations": len(active),
            "abstentions": len(rows) - len(active),
            "coverage": len(active) / len(rows) if rows else 0.0,
            "direction_accuracy": (sum((row.target > 0) == (direction > 0) for row, _, direction in active) / len(active)
                                   if active else None),
            "gross_directional_markout_usd": sum(grosses), "explicit_costs_usd": round_trip_cost * len(active),
            "net_directional_markout_usd": sum(nets),
            "mean_net_directional_markout_usd": sum(nets) / len(nets) if nets else None,
            "positive_net_rate": sum(value > 0 for value in nets) / len(nets) if nets else None,
            "regression_mae_points": sum(abs(value) for value in errors) / len(errors) if errors else None,
            "regression_rmse_points": math.sqrt(sum(value * value for value in errors) / len(errors)) if errors else None,
            "basis": "signed forward point change * direction * $2/MNQ point minus explicit round-trip costs; not fills or account P&L"}


def _subsets(feature_names: Sequence[str], available: Sequence[str]) -> list[tuple[str, ...]]:
    result = [(name,) for name in feature_names]
    if available:
        result.append(tuple(available))
    result.extend(itertools.combinations(available, 2))
    if len(available) >= 3:
        result.append(tuple(available[:min(4, len(available))]))
    seen, unique = set(), []
    for subset in result:
        if subset not in seen:
            seen.add(subset)
            unique.append(subset)
    return unique


def _trial_definitions(feature_names: Sequence[str], available: Sequence[str], seed: int, limit: int = MAX_TRIALS) -> list[dict]:
    definitions = []
    unavailable = set(feature_names) - set(available)
    for subset in _subsets(feature_names, available):
        if any(name in unavailable for name in subset):
            definitions.append({"model_kind": "small_mlp_multitask", "features": list(subset),
                                "status": "excluded", "reason": "feature unavailable in training",
                                "threshold": None})
    if available:
        for threshold in (0.50, 0.55, 0.60):
            definitions.append({"model_kind": "ridge_linear_multitask_baseline",
                                "features": list(available), "l2": 0.01, "threshold": threshold})
        for subset in _subsets(available, available):
            for hidden, learning_rate, epochs, l2, threshold in itertools.product(
                    (2, 4, 8), (0.005, 0.02), (40, 100), (0.0, 0.001), (0.50, 0.55, 0.60)):
                base = {"model_kind": "small_mlp_multitask", "features": list(subset),
                        "hidden_units": hidden, "learning_rate": learning_rate,
                        "epochs": epochs, "l2": l2, "threshold": threshold}
                base["seed"] = int(hashlib.sha256((str(seed) + canonical({k: v for k, v in base.items() if k != "threshold"})).encode()).hexdigest()[:8], 16)
                definitions.append(base)
                if len(definitions) >= limit:
                    for definition in definitions:
                        definition["trial_id"] = digest(definition)[:20]
                    return definitions[:limit]
    for definition in definitions:
        definition["trial_id"] = digest(definition)[:20]
    return definitions


def _write_once(path: Path, value: object) -> None:
    with path.open("x", encoding="utf-8", newline="\n") as output:
        output.write(canonical(value) + "\n")
        output.flush()
        os.fsync(output.fileno())


def _report_digest(report: dict) -> dict:
    result = json.loads(canonical(report))
    result["report_sha256"] = digest(result)
    return result


def run_research(input_path: str | Path, output_dir: str | Path, *, max_trials: int = 500,
                 seed: int = 1729, minimum_sessions: int = 15,
                 commission_per_side_usd: float = 0.75,
                 slippage_per_side_usd: float = 0.50,
                 holdout_registry_dir: str | Path | None = None) -> dict:
    """Run a bounded search, select on validation, then consume holdout once."""
    if type(max_trials) is not int or not 1 <= max_trials <= MAX_TRIALS:
        raise ConfluenceResearchError(f"max_trials must be an integer in [1, {MAX_TRIALS}]")
    if type(seed) is not int:
        raise ConfluenceResearchError("seed must be an integer")
    commission = _finite(commission_per_side_usd, "commission_per_side_usd")
    slippage = _finite(slippage_per_side_usd, "slippage_per_side_usd")
    if commission < 0 or slippage < 0 or commission + slippage <= 0:
        raise ConfluenceResearchError("explicit per-side costs must be nonnegative and total more than zero")
    input_path, output = Path(input_path).resolve(), Path(output_dir).resolve()
    if output == input_path or input_path in output.parents:
        raise ConfluenceResearchError("output cannot replace or contain the input file")
    output.mkdir(parents=True, exist_ok=False)
    input_hash = hashlib.sha256(input_path.read_bytes()).hexdigest() if input_path.is_file() else None
    try:
        metadata, records, feature_names = load_dataset(input_path)
        split = chronological_split(records, minimum_sessions)
        manifest = source_manifest()
        owned = {name: value for name, value in manifest.items()
                 if name in {"confluence_model.py", "confluence_research.py", "domain.py", "research_platform.py"}}
        costs = {"contract": "MNQ", "point_value_usd": POINT,
                 "commission_per_side_usd_per_mnq": commission,
                 "slippage_per_side_usd_per_mnq": slippage,
                 "round_trip_cost_usd_per_mnq": 2.0 * (commission + slippage)}
        plan = {"schema_version": SCHEMA_VERSION, "status": "offline_research_only",
                "dataset_sha256": metadata["dataset_sha256"], "input_file_sha256": input_hash,
                "source_status": metadata["source_status"], "source": metadata["source"],
                "seed": seed, "max_trials": max_trials, "minimum_sessions": minimum_sessions,
                "maximum_estimated_training_operations": MAX_TRAINING_OPERATIONS,
                "costs": costs, "feature_names": feature_names,
                "split_policy": "60/20/20 chronological futures sessions; prior label_end strictly before next availability",
                "selection_policy": "neural selected only by validation net directional markout with stable tie breaks",
                "holdout_policy": "exclusive durable dataset claim in preserved local registry before final evaluation",
                "latency_policy": "features at available_at; target starts there or later as attested by dataset provenance; no execution-latency simulation",
                "evaluation_design": "single chronological split; not rolling walk-forward certification",
                "source_manifest": owned, "promotion_eligible": False}
        _write_once(output / "plan.json", plan)
        if split["status"] != "ready":
            (output / "trials.jsonl").open("x", encoding="utf-8").close()
            report = _report_digest({"schema_version": 1, "status": "insufficient_data",
                                     "reason": split["reason"], "dataset_sha256": metadata["dataset_sha256"],
                                     "session_count": len(split["sessions"]), "split": {"sessions": split["sessions"]},
                                     "trials": [], "selection": None, "holdout_comparison": None,
                                     "promotion_eligible": False,
                                     "limitations": ["No model was selected or holdout consumed.",
                                                     "No profitability, broker-fill, or account-passing claim."]})
            _write_once(output / "report.json", report)
            return report

        train, validation, holdout = split["train"], split["validation"], split["holdout"]
        if min(len(train), len(validation), len(holdout)) < 2 or len({r.target > 0 for r in train}) < 2:
            (output / "trials.jsonl").open("x", encoding="utf-8").close()
            reason = "purged partitions need at least two records each and training needs both target directions"
            report = _report_digest({"schema_version": 1, "status": "insufficient_data", "reason": reason,
                                     "dataset_sha256": metadata["dataset_sha256"],
                                     "session_count": len(split["sessions"]),
                                     "split": {"session_dates": split["session_dates"], "purged": split["purged"],
                                               "counts": {"train": len(train), "validation": len(validation), "holdout": len(holdout)}},
                                     "trials": [], "selection": None, "holdout_comparison": None,
                                     "promotion_eligible": False,
                                     "limitations": ["No model was selected or holdout consumed.",
                                                     "No profitability, broker-fill, or account-passing claim."]})
            _write_once(output / "report.json", report)
            return report

        available = [name for name in feature_names if any(r.features[name] is not None for r in train)]
        definitions = _trial_definitions(feature_names, available, seed, max_trials)[:max_trials]
        trials, trained = [], {}
        training_operations = 0
        round_trip = costs["round_trip_cost_usd_per_mnq"]
        minimum_signals = max(2, math.ceil(len(validation) * 0.05))
        with (output / "trials.jsonl").open("x", encoding="utf-8", newline="\n") as ledger:
            for definition in definitions:
                trial = json.loads(canonical(definition))
                if trial.get("status") == "excluded":
                    trials.append(trial)
                    ledger.write(canonical(trial) + "\n")
                    continue
                try:
                    names = trial["features"]
                    rows = [r.features for r in train]
                    targets = [r.target for r in train]
                    fit_key = digest({key: trial[key] for key in trial if key not in {"threshold", "trial_id"}})
                    if fit_key not in trained:
                        width = 2 * len(names) + 1
                        estimated = (len(train) * width * width + width ** 3
                                     if trial["model_kind"].startswith("ridge") else
                                     len(train) * width * trial["hidden_units"] * trial["epochs"])
                        if training_operations + estimated > MAX_TRAINING_OPERATIONS:
                            trial.update(status="excluded", reason="estimated training operation budget exhausted",
                                         selection_eligible=False)
                            trials.append(trial)
                            ledger.write(canonical(trial) + "\n")
                            ledger.flush()
                            continue
                        training_operations += estimated
                        trained[fit_key] = (train_linear_baseline(rows, targets, names, l2=trial["l2"])
                                            if trial["model_kind"].startswith("ridge") else
                                            train_mlp(rows, targets, names, seed=trial["seed"],
                                                      hidden_units=trial["hidden_units"],
                                                      learning_rate=trial["learning_rate"],
                                                      epochs=trial["epochs"], l2=trial["l2"]))
                    metrics = _metrics(trained[fit_key], validation, trial["threshold"], round_trip)
                    trial.update(status="complete", validation=metrics,
                                 selection_eligible=metrics["directional_observations"] >= minimum_signals,
                                 model_sha256=trained[fit_key]["model_sha256"], fit_key=fit_key)
                except Exception as exc:
                    trial.update(status="failed", error_type=type(exc).__name__, error=str(exc),
                                 selection_eligible=False)
                trials.append(trial)
                ledger.write(canonical(trial) + "\n")
                ledger.flush()

        neural = [t for t in trials if t.get("status") == "complete" and t.get("selection_eligible")
                  and t["model_kind"] == "small_mlp_multitask"]
        baselines = [t for t in trials if t.get("status") == "complete" and t.get("selection_eligible")
                     and t["model_kind"].startswith("ridge")]
        key = lambda t: (t["validation"]["net_directional_markout_usd"],
                         -t["validation"]["regression_mae_points"], t["trial_id"])
        if not neural or not baselines:
            reason = "bounded search produced no supported neural and baseline validation candidates"
            report = _report_digest({"schema_version": 1, "status": "insufficient_data", "reason": reason,
                                     "dataset_sha256": metadata["dataset_sha256"], "costs": costs,
                                     "split": {"session_dates": split["session_dates"], "boundaries": split["boundaries"],
                                               "purged": split["purged"], "counts": {"train": len(train),
                                               "validation": len(validation), "holdout": len(holdout)}},
                                     "feature_availability": {name: sum(r.features[name] is not None for r in train)
                                                              for name in feature_names},
                                     "trials": trials, "selection": None, "holdout_comparison": None,
                                     "promotion_eligible": False,
                                     "limitations": ["Final holdout was not consumed.",
                                                     "No profitability, broker-fill, or account-passing claim."]})
            _write_once(output / "report.json", report)
            return report

        selected, baseline = max(neural, key=key), max(baselines, key=key)
        selected_model = validate_model(trained[selected["fit_key"]])
        baseline_model = validate_model(trained[baseline["fit_key"]])
        frozen_model = {"schema_version": 1, "artifact_kind": "confluence_shadow_model",
                        "status": "research_shadow_only", "dataset_sha256": metadata["dataset_sha256"],
                        "feature_version": metadata["source"].get("feature_version"),
                        "observation_policy": metadata["source"].get("observation_policy",
                            "unspecified_legacy_research_policy"),
                        "contract_ids": sorted({record.contract_id for record in records}),
                        "evaluation_sessions": list(split["sessions"]),
                        "training_sessions": split["session_dates"]["train"],
                        "validation_sessions": split["session_dates"]["validation"],
                        "feature_names": selected["features"], "threshold": selected["threshold"],
                        "model": selected_model, "promotion_eligible": False}
        frozen_model["artifact_sha256"] = digest(frozen_model)
        _write_once(output / "model.json", frozen_model)
        _write_once(output / "baseline.json", {"model": baseline_model, "threshold": baseline["threshold"],
                                               "trial_id": baseline["trial_id"]})
        registry = (Path(holdout_registry_dir) if holdout_registry_dir is not None else
                    Path(__file__).resolve().parent.parent / "data" / "confluence-holdouts")
        registry.mkdir(parents=True, exist_ok=True)
        # Exclusive creation arbitrates concurrent runs. Even partial writes/crashes
        # reserve the dataset; recovery cannot quietly reuse an exposed holdout.
        try:
            _write_once(registry / (metadata["dataset_sha256"] + ".json"), {
                "dataset_sha256": metadata["dataset_sha256"], "artifact_sha256": frozen_model["artifact_sha256"],
                "baseline_sha256": baseline_model["model_sha256"], "baseline_threshold": baseline["threshold"],
                "holdout_sessions": split["session_dates"]["holdout"], "run_directory": str(output)})
        except FileExistsError:
            report = _report_digest({"schema_version": 1, "status": "holdout_already_consumed",
                                     "dataset_sha256": metadata["dataset_sha256"], "trials": trials,
                                     "selection": {"basis": "validation_only", "model_artifact_sha256": frozen_model["artifact_sha256"]},
                                     "holdout_comparison": None, "promotion_eligible": False,
                                     "reason": "Preserved registry already reserves this dataset; no repeat holdout metrics."})
            _write_once(output / "report.json", report)
            return report
        # This is the sole holdout metric access after both choices are frozen.
        holdout_comparison = {
            "consumption_count": 1, "session_dates": split["session_dates"]["holdout"],
            "neural": _metrics(selected_model, holdout, selected["threshold"], round_trip),
            "baseline": _metrics(baseline_model, holdout, baseline["threshold"], round_trip),
            "abstain_baseline": {"records": len(holdout), "directional_observations": 0,
                                 "net_directional_markout_usd": 0.0, "explicit_costs_usd": 0.0},
            "interpretation": "matched directional forward markouts after explicit MNQ costs; not broker fills or account simulation"}
        if hashlib.sha256(input_path.read_bytes()).hexdigest() != input_hash:
            raise ConfluenceResearchError("input changed during research run")
        report = _report_digest({
            "schema_version": 1, "status": "research_only", "reason": "completed bounded offline comparison",
            "dataset_sha256": metadata["dataset_sha256"], "input_file_sha256": input_hash,
            "source_status": metadata["source_status"], "costs": costs,
            "session_count": len(split["sessions"]),
            "split": {"session_dates": split["session_dates"], "boundaries": split["boundaries"],
                      "purged": split["purged"], "counts": {"train": len(train),
                      "validation": len(validation), "holdout": len(holdout)}},
            "feature_availability": {name: sum(r.features[name] is not None for r in train)
                                     for name in feature_names},
            "trial_summary": {"attempted": len(trials),
                              "complete": sum(t.get("status") == "complete" for t in trials),
                              "failed": sum(t.get("status") == "failed" for t in trials),
                              "excluded": sum(t.get("status") == "excluded" for t in trials),
                              "bound": max_trials, "estimated_training_operations": training_operations},
            "trials": trials,
            "selection": {"basis": "validation_only", "neural_trial_id": selected["trial_id"],
                          "baseline_trial_id": baseline["trial_id"],
                          "model_artifact_sha256": frozen_model["artifact_sha256"]},
            "holdout_comparison": holdout_comparison, "promotion_eligible": False,
            "limitations": ["Thresholds are research review defaults, not certification.",
                            "Directional markouts do not model fills, brackets, sizing, drawdown, or account rules.",
                            "Dependent observations and small samples do not establish an edge.",
                            "Single chronological split is exploratory; repeated walk-forward and fresh forward shadow remain required.",
                            "Local registry guards exact dataset hashes only; changed, copied, or previously inspected data can still be exposed.",
                            "Input provenance attests target construction and latency; no executable quotes or fill latency are inferred.",
                            "No automatic promotion, broker execution, or Practice arming."]})
        _write_once(output / "report.json", report)
        return report
    except BaseException as exc:
        failed = output / "FAILED.json"
        if not failed.exists():
            _write_once(failed, {"status": "failed", "error_type": type(exc).__name__, "error": str(exc)})
        raise


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run offline MNQ confluence/neural research")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--max-trials", type=int, default=500)
    parser.add_argument("--seed", type=int, default=1729)
    parser.add_argument("--minimum-sessions", type=int, default=15)
    parser.add_argument("--commission-per-side-usd", type=float, required=True)
    parser.add_argument("--slippage-per-side-usd", type=float, required=True)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    report = run_research(args.input, args.output, max_trials=args.max_trials, seed=args.seed,
                          minimum_sessions=args.minimum_sessions,
                          commission_per_side_usd=args.commission_per_side_usd,
                          slippage_per_side_usd=args.slippage_per_side_usd)
    print(canonical({"status": report["status"], "report_sha256": report["report_sha256"]}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

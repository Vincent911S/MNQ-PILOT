"""Deterministic, dependency-free confluence challengers for offline research.

The serialized values are data, never executable objects.  This module has no
broker, account, risk, or order imports and its public score is explicitly a
shadow observation rather than an execution instruction.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
from typing import Mapping, Sequence


MODEL_SCHEMA_VERSION = 1


class ModelError(ValueError):
    """Raised when model inputs or a frozen model are unsafe."""


def _canonical(value: object) -> str:
    try:
        return json.dumps(value, allow_nan=False, ensure_ascii=False,
                          separators=(",", ":"), sort_keys=True)
    except (TypeError, ValueError) as exc:
        raise ModelError(f"model is not strict JSON: {exc}") from exc


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical(value).encode("utf-8")).hexdigest()


def _number(value: object, name: str) -> float:
    if isinstance(value, bool):
        raise ModelError(f"{name} must be finite")
    try:
        result = float(value)
    except (TypeError, ValueError) as exc:
        raise ModelError(f"{name} must be finite") from exc
    if not math.isfinite(result):
        raise ModelError(f"{name} must be finite")
    return result


def _scaler(rows: Sequence[Mapping[str, float | None]], names: Sequence[str]) -> dict:
    means, scales, available = [], [], []
    for name in names:
        values = [_number(row[name], name) for row in rows if row.get(name) is not None]
        if not values:
            raise ModelError(f"feature {name!r} is unavailable in training")
        mean = sum(values) / len(values)
        variance = sum((value - mean) ** 2 for value in values) / len(values)
        means.append(mean)
        scales.append(math.sqrt(variance) or 1.0)
        available.append(len(values))
    return {"means": means, "scales": scales, "available_counts": available,
            "missing_encoding": "train_mean_plus_indicator"}


def _encode(features: Mapping[str, object], names: Sequence[str], scaler: Mapping[str, object]) -> list[float]:
    means = scaler["means"]
    scales = scaler["scales"]
    if not isinstance(means, list) or not isinstance(scales, list):
        raise ModelError("scaler is malformed")
    values, missing = [], []
    for index, name in enumerate(names):
        raw = features.get(name)
        if raw is None:
            values.append(0.0)
            missing.append(1.0)
        else:
            number = _number(raw, name)
            values.append((number - float(means[index])) / float(scales[index]))
            missing.append(0.0)
    return values + missing


def _sigmoid(value: float) -> float:
    if value >= 0:
        z = math.exp(-min(value, 700.0))
        return 1.0 / (1.0 + z)
    z = math.exp(max(value, -700.0))
    return z / (1.0 + z)


def _freeze(payload: dict) -> dict:
    frozen = json.loads(_canonical(payload))
    frozen["model_sha256"] = _digest(frozen)
    return frozen


def train_mlp(rows: Sequence[Mapping[str, float | None]], targets: Sequence[float],
              feature_names: Sequence[str], *, seed: int, hidden_units: int = 4,
              learning_rate: float = 0.01, epochs: int = 80,
              l2: float = 0.001) -> dict:
    """Fit a small full-batch multi-task MLP with train-only normalization."""
    names = list(feature_names)
    if not rows or len(rows) != len(targets) or not names or len(set(names)) != len(names):
        raise ModelError("training rows, targets, and unique features are required")
    if type(seed) is not int or type(hidden_units) is not int or not 1 <= hidden_units <= 32:
        raise ModelError("seed must be an integer and hidden_units must be in [1, 32]")
    if type(epochs) is not int or not 1 <= epochs <= 2_000:
        raise ModelError("epochs must be in [1, 2000]")
    learning_rate = _number(learning_rate, "learning_rate")
    l2 = _number(l2, "l2")
    if not 0 < learning_rate <= 0.5 or not 0 <= l2 <= 1:
        raise ModelError("learning_rate or l2 is outside the bounded range")
    y = [_number(value, "target") for value in targets]
    scaler = _scaler(rows, names)
    x = [_encode(row, names, scaler) for row in rows]
    target_mean = sum(y) / len(y)
    target_scale = math.sqrt(sum((value - target_mean) ** 2 for value in y) / len(y)) or 1.0
    normalized = [(value - target_mean) / target_scale for value in y]
    classes = [1.0 if value > 0 else 0.0 for value in y]
    if len(set(classes)) < 2:
        raise ModelError("training targets require both directions")

    rng = random.Random(seed)
    width = len(x[0])
    limit = math.sqrt(6.0 / (width + hidden_units))
    hidden_weights = [[rng.uniform(-limit, limit) for _ in range(width)] for _ in range(hidden_units)]
    hidden_bias = [0.0] * hidden_units
    reg_weights = [rng.uniform(-limit, limit) for _ in range(hidden_units)]
    class_weights = [rng.uniform(-limit, limit) for _ in range(hidden_units)]
    reg_bias = class_bias = 0.0
    count = float(len(x))

    for _ in range(epochs):
        ghw = [[0.0] * width for _ in range(hidden_units)]
        ghb = [0.0] * hidden_units
        grw = [0.0] * hidden_units
        gcw = [0.0] * hidden_units
        grb = gcb = 0.0
        for vector, expected, category in zip(x, normalized, classes):
            hidden = [math.tanh(sum(w * value for w, value in zip(weights, vector)) + bias)
                      for weights, bias in zip(hidden_weights, hidden_bias)]
            regression = sum(w * value for w, value in zip(reg_weights, hidden)) + reg_bias
            probability = _sigmoid(sum(w * value for w, value in zip(class_weights, hidden)) + class_bias)
            dreg = regression - expected
            dclass = probability - category
            for h in range(hidden_units):
                grw[h] += dreg * hidden[h]
                gcw[h] += dclass * hidden[h]
                dh = (dreg * reg_weights[h] + dclass * class_weights[h]) * (1.0 - hidden[h] ** 2)
                ghb[h] += dh
                for j, value in enumerate(vector):
                    ghw[h][j] += dh * value
            grb += dreg
            gcb += dclass
        for h in range(hidden_units):
            reg_weights[h] -= learning_rate * (grw[h] / count + l2 * reg_weights[h])
            class_weights[h] -= learning_rate * (gcw[h] / count + l2 * class_weights[h])
            hidden_bias[h] -= learning_rate * ghb[h] / count
            for j in range(width):
                hidden_weights[h][j] -= learning_rate * (ghw[h][j] / count + l2 * hidden_weights[h][j])
        reg_bias -= learning_rate * grb / count
        class_bias -= learning_rate * gcb / count

    return _freeze({
        "schema_version": MODEL_SCHEMA_VERSION,
        "model_kind": "small_mlp_multitask",
        "research_status": "shadow_only_no_orders",
        "feature_names": names,
        "input_layout": ["standardized_values", "missing_indicators"],
        "scaler": scaler,
        "target_scaler": {"mean": target_mean, "scale": target_scale},
        "hyperparameters": {"seed": seed, "hidden_units": hidden_units,
                            "learning_rate": learning_rate, "epochs": epochs, "l2": l2},
        "weights": {"hidden": hidden_weights, "hidden_bias": hidden_bias,
                    "regression": reg_weights, "regression_bias": reg_bias,
                    "classification": class_weights, "classification_bias": class_bias},
    })


def _solve(matrix: list[list[float]], values: list[float]) -> list[float]:
    size = len(values)
    augmented = [row[:] + [values[index]] for index, row in enumerate(matrix)]
    for column in range(size):
        pivot = max(range(column, size), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) < 1e-12:
            raise ModelError("baseline system is singular")
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]
        divisor = augmented[column][column]
        augmented[column] = [value / divisor for value in augmented[column]]
        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            augmented[row] = [value - factor * base
                              for value, base in zip(augmented[row], augmented[column])]
    return [augmented[index][-1] for index in range(size)]


def train_linear_baseline(rows: Sequence[Mapping[str, float | None]], targets: Sequence[float],
                          feature_names: Sequence[str], *, l2: float = 0.01) -> dict:
    """Fit a deterministic ridge-linear comparator on the same train-only encoding."""
    names = list(feature_names)
    if not rows or len(rows) != len(targets) or not names:
        raise ModelError("baseline requires rows, targets, and features")
    l2 = _number(l2, "l2")
    if not 0 < l2 <= 10:
        raise ModelError("baseline l2 must be in (0, 10]")
    y = [_number(value, "target") for value in targets]
    classes = [1.0 if value > 0 else 0.0 for value in y]
    if len(set(classes)) < 2:
        raise ModelError("training targets require both directions")
    scaler = _scaler(rows, names)
    design = [[1.0] + _encode(row, names, scaler) for row in rows]
    width = len(design[0])
    gram = [[sum(row[i] * row[j] for row in design) + (l2 if i == j and i else 0.0)
             for j in range(width)] for i in range(width)]
    reg_rhs = [sum(row[i] * value for row, value in zip(design, y)) for i in range(width)]
    cls_rhs = [sum(row[i] * value for row, value in zip(design, classes)) for i in range(width)]
    return _freeze({
        "schema_version": MODEL_SCHEMA_VERSION,
        "model_kind": "ridge_linear_multitask_baseline",
        "research_status": "shadow_only_no_orders",
        "feature_names": names,
        "input_layout": ["standardized_values", "missing_indicators"],
        "scaler": scaler,
        "hyperparameters": {"l2": l2},
        "weights": {"regression": _solve(gram, reg_rhs),
                    "classification": _solve(gram, cls_rhs)},
    })


def validate_model(model: Mapping[str, object]) -> dict:
    frozen = json.loads(_canonical(model))
    if not isinstance(frozen, dict):
        raise ModelError("model must be an object")
    claimed = frozen.pop("model_sha256", None)
    if not isinstance(claimed, str) or claimed != _digest(frozen):
        raise ModelError("model digest does not match its frozen content")
    if type(frozen.get("schema_version")) is not int or frozen["schema_version"] != MODEL_SCHEMA_VERSION or frozen.get("research_status") != "shadow_only_no_orders":
        raise ModelError("unsupported model schema or status")
    names = frozen.get("feature_names")
    if not isinstance(names, list) or not 1 <= len(names) <= 128 or not all(isinstance(n, str) and n for n in names) or len(set(names)) != len(names):
        raise ModelError("feature_names are malformed")

    def number(value):
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ModelError("model values must be finite JSON numbers")
        return value

    def vector(value, size, label):
        if not isinstance(value, list) or len(value) != size:
            raise ModelError(f"{label} dimensions are malformed")
        for item in value:
            number(item)

    try:
        scaler = frozen["scaler"]
        vector(scaler["means"], len(names), "scaler")
        vector(scaler["scales"], len(names), "scaler")
        if any(v <= 0 for v in scaler["scales"]):
            raise ModelError("scaler values must be positive")
        if scaler.get("missing_encoding") != "train_mean_plus_indicator" or frozen.get("input_layout") != ["standardized_values", "missing_indicators"]:
            raise ModelError("unsupported input encoding")
        counts = scaler["available_counts"]
        if not isinstance(counts, list) or len(counts) != len(names) or any(type(v) is not int or v <= 0 for v in counts):
            raise ModelError("availability counts are malformed")
        width = 2 * len(names)
        weights = frozen["weights"]
        kind = frozen.get("model_kind")
        if kind == "small_mlp_multitask":
            hidden = weights["hidden"]
            if not isinstance(hidden, list) or not 1 <= len(hidden) <= 32:
                raise ModelError("hidden weights are malformed")
            for row in hidden:
                vector(row, width, "hidden weights")
            for name in ("hidden_bias", "regression", "classification"):
                vector(weights[name], len(hidden), name)
            number(weights["regression_bias"])
            number(weights["classification_bias"])
            number(frozen["target_scaler"]["mean"])
            if number(frozen["target_scaler"]["scale"]) <= 0:
                raise ModelError("target scaler is malformed")
        elif kind == "ridge_linear_multitask_baseline":
            vector(weights["regression"], width + 1, "regression")
            vector(weights["classification"], width + 1, "classification")
        else:
            raise ModelError("unsupported model kind")
    except (KeyError, TypeError, ValueError, AttributeError) as exc:
        if isinstance(exc, ModelError):
            raise
        raise ModelError("model dimensions are malformed") from exc
    frozen["model_sha256"] = claimed
    return frozen


def predict(model: Mapping[str, object], features: Mapping[str, object]) -> dict:
    frozen = validate_model(model)
    names = frozen["feature_names"]
    vector = _encode(features, names, frozen["scaler"])
    weights = frozen["weights"]
    if frozen["model_kind"] == "small_mlp_multitask":
        hidden = [math.tanh(sum(weight * value for weight, value in zip(row, vector)) + bias)
                  for row, bias in zip(weights["hidden"], weights["hidden_bias"])]
        normalized = sum(weight * value for weight, value in zip(weights["regression"], hidden)) + weights["regression_bias"]
        expected = normalized * frozen["target_scaler"]["scale"] + frozen["target_scaler"]["mean"]
        probability = _sigmoid(sum(weight * value for weight, value in zip(weights["classification"], hidden)) + weights["classification_bias"])
    else:
        design = [1.0] + vector
        expected = sum(weight * value for weight, value in zip(weights["regression"], design))
        probability = min(1.0, max(0.0, sum(weight * value for weight, value in zip(weights["classification"], design))))
    if not math.isfinite(expected) or not math.isfinite(probability):
        raise ModelError("model produced a nonfinite score")
    return {"expected_signed_points": expected, "probability_up": probability,
            "directional_score": 2.0 * probability - 1.0}


def validate_shadow_artifact(value: Mapping[str, object]) -> dict:
    """Validate the frozen wrapper independently of data readiness or inference."""
    if not isinstance(value, Mapping) or value.get('artifact_kind') != 'confluence_shadow_model':
        raise ModelError('frozen shadow artifact required')
    artifact = dict(value)
    claimed = artifact.pop("artifact_sha256", None)
    actual = hashlib.sha256(json.dumps(artifact, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    if (claimed != actual or artifact.get("status") != "research_shadow_only"
            or artifact.get("promotion_eligible") is not False
            or type(artifact.get("schema_version")) is not int or artifact["schema_version"] != 1
            or type(artifact.get("threshold")) not in (int, float)
            or not 0.5 <= artifact["threshold"] < 1
            or not isinstance(artifact.get("model"), dict)):
        raise ModelError("invalid shadow artifact")
    model = validate_model(artifact["model"])
    if artifact.get("feature_names") != model["feature_names"]:
        raise ModelError("shadow artifact feature identity does not match model")
    return {**artifact, 'artifact_sha256': claimed}


def shadow_score(model: Mapping[str, object], features: Mapping[str, object], *, threshold: float | None = None) -> dict:
    """Return a typed research observation; it contains no executable order fields."""
    if model.get("artifact_kind") == "confluence_shadow_model":
        artifact = validate_shadow_artifact(model)
        model = validate_model(artifact["model"])
        threshold = artifact["threshold"] if threshold is None else threshold
    threshold = _number(0.55 if threshold is None else threshold, "threshold")
    if not 0.5 <= threshold < 1:
        raise ModelError("threshold must be in [0.5, 1)")
    score = predict(model, features)
    probability = score["probability_up"]
    direction = 1 if probability >= threshold else -1 if probability <= 1.0 - threshold else 0
    return {"schema_version": 1, "status": "shadow_research_score",
            "model_sha256": model.get("model_sha256"), "threshold": threshold,
            "direction": direction, **score,
            "execution_authorized": False, "promotion_eligible": False}

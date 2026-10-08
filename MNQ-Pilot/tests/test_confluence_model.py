import copy
import math
import unittest

from pilot.confluence_model import (ModelError, predict, shadow_score,
                                    train_linear_baseline, train_mlp,
                                    validate_model)


class ConfluenceModelTests(unittest.TestCase):
    def setUp(self):
        self.rows = [{"x": float(i), "optional": None if i % 3 == 0 else float(i % 2)}
                     for i in range(-8, 9)]
        self.targets = [row["x"] * 0.25 + (-0.1 if i % 2 else 0.1)
                        for i, row in enumerate(self.rows)]

    def test_mlp_is_seeded_strict_json_and_returns_shadow_score_only(self):
        first = train_mlp(self.rows, self.targets, ["x", "optional"], seed=19,
                          hidden_units=4, epochs=40)
        second = train_mlp(self.rows, self.targets, ["x", "optional"], seed=19,
                           hidden_units=4, epochs=40)
        self.assertEqual(first, second)
        self.assertEqual(validate_model(first), first)
        score = shadow_score(first, {"x": 2.0, "optional": None}, threshold=0.55)
        self.assertEqual(score["status"], "shadow_research_score")
        self.assertFalse(score["execution_authorized"])
        self.assertNotIn("quantity", score)
        self.assertNotIn("order", score)
        self.assertTrue(math.isfinite(score["expected_signed_points"]))

    def test_missing_values_are_train_mean_encoded_and_all_missing_is_rejected(self):
        model = train_linear_baseline(self.rows, self.targets, ["x", "optional"])
        missing = predict(model, {"x": None, "optional": None})
        self.assertTrue(math.isfinite(missing["probability_up"]))
        with self.assertRaisesRegex(ModelError, "unavailable in training"):
            train_mlp([{"gamma": None}, {"gamma": None}], [-1, 1], ["gamma"], seed=1)

    def test_digest_and_dimensions_detect_model_tampering(self):
        model = train_mlp(self.rows, self.targets, ["x"], seed=3, epochs=5)
        changed = copy.deepcopy(model)
        changed["weights"]["regression"][0] += 1
        with self.assertRaisesRegex(ModelError, "digest"):
            validate_model(changed)
        malformed = copy.deepcopy(model)
        malformed["weights"]["hidden"][0].append(1)
        malformed.pop("model_sha256")
        import hashlib, json
        malformed["model_sha256"] = hashlib.sha256(json.dumps(
            malformed, allow_nan=False, ensure_ascii=False,
            separators=(",", ":"), sort_keys=True).encode()).hexdigest()
        with self.assertRaisesRegex(ModelError, "hidden weights"):
            validate_model(malformed)

    def test_rehashed_malformed_numeric_payloads_fail_validation(self):
        import hashlib, json
        model = train_mlp(self.rows, self.targets, ["x"], seed=3, epochs=5)
        for group, key, value in [("weights", "regression_bias", "1"),
                                  ("weights", "classification_bias", True),
                                  ("target_scaler", "scale", 0),
                                  ("scaler", "means", ["0"])]:
            malformed = copy.deepcopy(model)
            malformed[group][key] = value
            malformed.pop("model_sha256")
            malformed["model_sha256"] = hashlib.sha256(json.dumps(
                malformed, allow_nan=False, ensure_ascii=False,
                separators=(",", ":"), sort_keys=True).encode()).hexdigest()
            with self.assertRaises(ModelError):
                validate_model(malformed)


if __name__ == "__main__":
    unittest.main()

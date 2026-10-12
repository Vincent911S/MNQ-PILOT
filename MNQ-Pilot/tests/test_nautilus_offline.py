"""Offline-only Nautilus plumbing and evidence tests.

Set MNQ_NAUTILUS_SMOKE=1 with the pinned .venv-learned interpreter to exercise
the actual BacktestEngine. The ordinary suite needs no Nautilus dependency.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from pilot import nautilus_offline as offline

TEST_TEMP = Path(__file__).resolve().parents[1] / "reports"


def dataset(count=5):
    start = datetime(2026, 10, 9, 14, 0, tzinfo=timezone.utc)
    bars = []
    for index in range(count):
        stamp = start + timedelta(minutes=index)
        px = 25000 + index * 0.25
        bars.append({
            "timestamp": stamp.isoformat().replace("+00:00", "Z"),
            "available_at": (stamp + timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
            "open": px, "high": px + 0.25, "low": px - 0.25,
            "close": px, "volume": 20,
        })
    return {
        "schema_version": 1, "contract_id": "CON.F.US.MNQ.Z26",
        "interval_seconds": 60, "source_status": "synthetic",
        "source": {"origin": "synthetic_fixture", "availability_basis": "synthetic_completed_bar"},
        "bars": bars,
    }


class NautilusOfflineTests(unittest.TestCase):
    def test_config_and_contract_reject_invalid_inputs(self):
        for kwargs in ({"hold_bars": 0}, {"hold_bars": True},
                       {"slippage_ticks": -1}, {"slippage_ticks": 1.5},
                       {"commission_per_side": "NaN"}, {"commission_per_side": "-0.01"},
                       {"commission_per_side": "0.005"}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                offline.OfflineConfig(**kwargs)
        self.assertEqual(offline.simulation_symbol("CON.F.US.MNQ.Z26"), "MNQZ26")
        self.assertEqual(offline.simulation_symbol("MNQZ26.GLBX"), "MNQZ26")
        for bad in ("MNQ", "MNQ.CONTINUOUS", "ESZ26.GLBX", "CON.F.US.MNQ", "MNQZ26"):
            with self.subTest(contract=bad), self.assertRaises(ValueError):
                offline.simulation_symbol(bad)
        self.assertEqual(offline._utc_ns("2026-10-09T14:00:00Z"),
                         offline._utc_ns("2026-10-09T04:00:00-10:00"))

    def test_policy_submits_once_and_waits_for_actual_entry_fill(self):
        policy = offline.PlumbingPolicy(2)
        self.assertEqual(policy.on_bar(), "BUY")
        self.assertIsNone(policy.on_bar())
        policy.on_fill("BUY")
        self.assertIsNone(policy.on_bar())
        self.assertEqual(policy.on_bar(), "SELL")
        self.assertIsNone(policy.on_bar())
        self.assertFalse(policy.exit_filled)
        policy.on_fill("SELL")
        self.assertTrue(policy.exit_filled)

    def test_missing_dependency_fails_without_loading_live_code(self):
        with patch.object(offline, "version", side_effect=offline.PackageNotFoundError):
            with self.assertRaisesRegex(RuntimeError, "venv-learned"):
                offline._native_backend(dataset(), offline.OfflineConfig(), "MNQZ26")

    def test_evidence_contains_provenance_and_keeps_open_position_unresolved(self):
        source = dataset(2)
        decision = offline._utc_ns(source["bars"][0]["available_at"])
        next_data = offline._utc_ns(source["bars"][1]["available_at"])
        fake_result = {
            "policy": {"requests": [{"side": "BUY", "decision_available_ns": decision,
                                      "order_id": "A"}],
                       "fill_events": [{"side": "BUY", "ts_event_ns": next_data,
                                        "price": "25000.00", "quantity": "1", "order_id": "A"}],
                       "exit_filled": False},
            "open_position_count": 1, "position_state": "open_or_unresolved",
            "reports": {"orders": [{"status": "FILLED"}], "order_fills": [],
                        "positions": [{"is_open": True}]},
        }
        TEST_TEMP.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_TEMP) as temp:
            input_path = Path(temp) / "input.json"
            input_path.write_text(json.dumps(source), encoding="utf-8")
            output = Path(temp) / "evidence"
            with patch.object(offline, "load_dataset", return_value=source):
                offline.run_offline(input_path, output, offline.OfflineConfig(slippage_ticks=2),
                                    backend=lambda *_: fake_result)
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            result = json.loads((output / "result.json").read_text(encoding="utf-8"))
            status = json.loads((output / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["source_contract_id"], "CON.F.US.MNQ.Z26")
            self.assertEqual(manifest["input_sha256"], offline.sha256_file(input_path))
            self.assertEqual(manifest["source_code_sha256"], offline._source_hashes())
            self.assertEqual(status["input_sha256"], manifest["input_sha256"])
            self.assertEqual(status["manifest_sha256"], offline.sha256_file(output / "manifest.json"))
            self.assertEqual(status["result_sha256"], offline.sha256_file(output / "result.json"))
            self.assertFalse(manifest["promotion_approved"])
            self.assertFalse(manifest["execution_approved"])
            self.assertEqual(result["position_state"], "open_or_unresolved")
            self.assertIsNone(result["external_slippage_sensitivity"]["net_usd"])
            with self.assertRaises(FileExistsError):
                offline.run_offline(input_path, output, backend=lambda *_: fake_result)

    def test_same_bar_or_prior_fill_is_rejected_and_failure_retained(self):
        source = dataset(2)
        decision = offline._utc_ns(source["bars"][0]["available_at"])
        fake_result = {
            "policy": {"requests": [{"order_id": "A", "decision_available_ns": decision}],
                       "fill_events": [{"order_id": "A", "ts_event_ns": decision}]},
        }
        TEST_TEMP.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_TEMP) as temp:
            input_path = Path(temp) / "input.json"
            input_path.write_text(json.dumps(source), encoding="utf-8")
            output = Path(temp) / "evidence"
            with patch.object(offline, "load_dataset", return_value=source):
                with self.assertRaisesRegex(RuntimeError, "subsequent completed-bar data"):
                    offline.run_offline(input_path, output, backend=lambda *_: fake_result)
            status = json.loads((output / "status.json").read_text(encoding="utf-8"))
            self.assertEqual(status["status"], "failed")
            self.assertEqual(status["manifest_sha256"], offline.sha256_file(output / "manifest.json"))
            self.assertIsNone(status["result_sha256"])
            self.assertFalse((output / "result.json").exists())

    def test_gap_and_cross_session_rejected_before_engine_or_artifacts(self):
        gap = dataset(3)
        for key in ("timestamp", "available_at"):
            shifted = offline.utc(gap["bars"][2][key]) + timedelta(minutes=1)
            gap["bars"][2][key] = shifted.isoformat().replace("+00:00", "Z")
        boundary = dataset(2)
        start = datetime(2026, 10, 8, 21, 58, tzinfo=timezone.utc)
        for index, row in enumerate(boundary["bars"]):
            stamp = start + timedelta(minutes=index)
            row["timestamp"] = stamp.isoformat().replace("+00:00", "Z")
            row["available_at"] = (stamp + timedelta(minutes=1)).isoformat().replace("+00:00", "Z")
        for source, reason in ((gap, "gap or overlap"), (boundary, "futures trading-day boundary")):
            with self.subTest(reason=reason):
                TEST_TEMP.mkdir(exist_ok=True)
                with tempfile.TemporaryDirectory(dir=TEST_TEMP) as temp:
                    input_path = Path(temp) / "input.json"
                    input_path.write_text(json.dumps(source), encoding="utf-8")
                    output = Path(temp) / "evidence"
                    with self.assertRaisesRegex(ValueError, reason):
                        offline.run_offline(input_path, output,
                                            backend=lambda *_: self.fail("Engine called for invalid coverage"))
                    self.assertFalse(output.exists())

    def test_slippage_is_separate_from_native_commission(self):
        fills = [{"side": "BUY", "price": "25000.00", "quantity": "1"},
                 {"side": "SELL", "price": "25001.00", "quantity": "1"}]
        result = {"position_state": "flat_verified_by_cache"}
        scenario = offline._slippage_scenario(fills, result,
                                               offline.OfflineConfig(commission_per_side=Decimal("0.50"),
                                                                     slippage_ticks=1))
        self.assertEqual(scenario["round_trip_extra_usd"], "1.00")
        self.assertEqual(scenario["net_usd"], "0.00")

    @unittest.skipUnless(os.environ.get("MNQ_NAUTILUS_SMOKE") == "1",
                         "Run explicitly in .venv-learned with MNQ_NAUTILUS_SMOKE=1")
    def test_actual_backtest_engine_smoke(self):
        TEST_TEMP.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=TEST_TEMP) as temp:
            input_path = Path(temp) / "synthetic.json"
            input_path.write_text(json.dumps(dataset(7)), encoding="utf-8")
            output = offline.run_offline(input_path, Path(temp) / "evidence",
                                         offline.OfflineConfig(hold_bars=2,
                                                               commission_per_side="0.50",
                                                               slippage_ticks=1))
            result = json.loads((output / "result.json").read_text(encoding="utf-8"))
            manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(manifest["source_status"], "synthetic")
            self.assertEqual(manifest["input_sha256"], offline.sha256_file(input_path))
        self.assertEqual(result["engine_version"], offline.NAUTILUS_VERSION)
        self.assertEqual(result["instrument_terms"]["tick_size_points"], "0.25")
        self.assertEqual(result["instrument_terms"]["point_value_usd"], "2")
        self.assertEqual(result["position_state"], "flat_verified_by_cache")
        self.assertEqual(len(result["policy"]["fill_events"]), 2)
        for fill in result["policy"]["fill_events"]:
            request = next(row for row in result["policy"]["requests"]
                           if row["order_id"] == fill["order_id"])
            self.assertGreater(fill["ts_event_ns"], request["decision_available_ns"])
        self.assertTrue(result["reports"]["orders"])
        self.assertTrue(result["reports"]["order_fills"])
        self.assertTrue(result["reports"]["positions"])
        self.assertEqual(result["reports"]["order_fills"][0]["commissions"], ["0.50 USD"])
        self.assertEqual(result["external_slippage_sensitivity"]["net_usd"], "-0.50")

    @unittest.skipUnless(os.environ.get("MNQ_NAUTILUS_SMOKE") == "1",
                         "Run explicitly in .venv-learned with MNQ_NAUTILUS_SMOKE=1")
    def test_actual_no_next_bar_cannot_fill(self):
        result = offline._native_backend(dataset(1), offline.OfflineConfig(), "MNQZ26")
        self.assertEqual(len(result["policy"]["requests"]), 1)
        self.assertEqual(result["policy"]["fill_events"], [])
        self.assertNotEqual(result["position_state"], "flat_verified_by_cache")


if __name__ == "__main__":
    unittest.main()

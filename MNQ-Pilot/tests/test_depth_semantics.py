"""Synthetic offline tests for depth semantics comparison."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from pilot.depth_semantics import SemanticsError, analyze_capture, main


CONTRACT = {"id": "CON.F.US.MNQ.Z26", "name": "MNQZ6", "tick_size": 0.25}
PROBE_HASH = "a" * 64


def payload(kind=1, price=100.0, volume=1, current=1, timestamp="2026-09-21T22:40:25.000000Z"):
    return {"timestamp": timestamp, "type": kind, "price": price,
            "volume": volume, "currentVolume": current}


def metadata():
    return {"record_type": "metadata", "schema_version": 1, "provider": "projectx",
            "run_id": "run-1", "connection_id": "connection-1", "contract": CONTRACT,
            "max_total_observations": 10_000, "probe_source_sha256": PROBE_HASH}


def observation(sequence, value, phase="post_ack", received=None):
    return {"record_type": "depth_observation", "schema_version": 1,
            "provider": "projectx", "run_id": "run-1", "connection_id": "connection-1",
            "contract": CONTRACT, "receipt_sequence": sequence,
            "subscription_phase": phase,
            "received_at": received or "2026-09-21T22:40:25.000000Z",
            "payload": value}


def rows_for(values=None, phases=None):
    values = values or [payload()]
    phases = phases or ["post_ack"] * len(values)
    rows = [metadata()]
    rows += [observation(index, value, phases[index - 1])
             for index, value in enumerate(values, 1)]
    pre = phases.count("pre_ack")
    rows.append({"record_type": "summary", "schema_version": 1, "provider": "projectx",
                 "run_id": "run-1", "connection_id": "connection-1",
                 "ack_received": True, "termination_reason": "completed_duration",
                 "counts": {"accepted": len(values), "invalid": 0, "foreign": 0,
                            "pre_ack": pre}, "total_observations": len(values)})
    return rows


class DepthSemanticsTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.capture = Path(self.temp.name) / "capture.jsonl"

    def write(self, rows, *, newline=True):
        data = "\n".join(json.dumps(row, separators=(",", ":")) for row in rows)
        if newline:
            data += "\n"
        self.capture.write_text(data, encoding="utf-8")
        return self.capture.read_bytes()

    def reason(self, rows):
        self.write(rows)
        with self.assertRaises(SemanticsError) as caught:
            analyze_capture(self.capture)
        return str(caught.exception)

    def test_compares_three_hypotheses_without_certifying_quantities(self):
        values = [
            payload(6, 0, 0, 0, "0001-01-01T00:00:00.000000Z"),
            payload(1, 101, 10, 0), payload(2, 100, 8, 0),
            payload(1, 101, 12, 0), payload(2, 99, 0, 0),
            payload(9, 100, 0, 0), payload(10, 101, 0, 0),
            payload(2, 102, 3, 0), payload(6, 0, 0, 0),
        ]
        phases = ["pre_ack", "pre_ack"] + ["post_ack"] * 7
        raw = self.write(rows_for(values, phases))
        report = analyze_capture(self.capture)

        self.assertFalse(report.ready)
        self.assertEqual(report.status, "hypothetical_not_provider_certified")
        self.assertEqual(report.capture_sha256, hashlib.sha256(raw).hexdigest())
        self.assertEqual((report.pre_ack_observations, report.post_ack_observations), (2, 7))
        self.assertEqual(report.sentinel_year_1_timestamps, 1)
        self.assertEqual(report.type_counts, {"1": 2, "2": 3, "6": 2, "9": 1, "10": 1})
        volume = report.volume_absolute
        self.assertEqual((volume.insert, volume.replace, volume.delete_absent), (3, 1, 1))
        self.assertEqual((volume.best_bid_matches, volume.best_ask_matches), (1, 1))
        self.assertEqual((volume.notification_quantity_matches,
                          volume.notification_quantity_mismatches), (0, 2))
        self.assertEqual((volume.two_sided_steps, volume.crossed_steps), (4, 1))
        self.assertEqual((volume.ending_bid_levels, volume.ending_ask_levels), (0, 0))
        current = report.current_volume_absolute
        self.assertEqual((current.insert, current.delete_absent), (0, 5))
        self.assertEqual((current.best_bid_mismatches, current.best_ask_mismatches), (1, 1))
        self.assertEqual(report.volume_additive_zero_delete.status,
                         "hypothetical_not_provider_certified")
        self.assertIn("cannot_validate_quantity", report.best_price_consistency_scope)

    def test_absolute_and_additive_replacement_are_distinct_but_not_certified(self):
        values = [payload(1, 101, 2, 2), payload(1, 101, 3, 3),
                  payload(2, 100, 1, 1), payload(10, 101, 3, 0)]
        self.write(rows_for(values))
        report = analyze_capture(self.capture)
        self.assertEqual(report.volume_absolute.replace, 1)
        self.assertEqual(report.volume_additive_zero_delete.replace, 1)
        self.assertEqual(report.volume_absolute.notification_quantity_matches, 1)
        self.assertEqual(report.volume_additive_zero_delete.notification_quantity_mismatches, 1)
        self.assertEqual(report.volume_absolute.status, report.volume_additive_zero_delete.status)

    def test_locked_book_is_not_counted_as_crossed(self):
        self.write(rows_for([payload(1, 100, 1, 1), payload(2, 100, 1, 1)]))
        report = analyze_capture(self.capture)
        self.assertEqual((report.volume_absolute.two_sided_steps,
                          report.volume_absolute.crossed_steps), (1, 0))

    def test_bid_quantity_disagreement_is_retained_then_next_notification_matches(self):
        values = [
            payload(2, 100.0, 3, 3),
            payload(9, 100.0, 2, 2),
            payload(2, 100.0, 2, 2),
            payload(9, 100.0, 2, 2),
        ]
        self.write(rows_for(values))
        report = analyze_capture(self.capture)
        stats = report.volume_absolute
        self.assertEqual((stats.notification_quantity_mismatches,
                          stats.notification_quantity_matches), (1, 1))
        self.assertFalse(report.ready)

    def test_bid_mismatch_is_not_silently_corrected_before_zero_delete_moves_best(self):
        values = [
            payload(2, 100.0, 8, 8),
            payload(2, 99.75, 4, 4),
            payload(9, 100.0, 6, 6),
            payload(2, 100.0, 0, 0),
            payload(9, 99.75, 4, 4),
        ]
        self.write(rows_for(values))
        report = analyze_capture(self.capture)
        stats = report.volume_absolute
        self.assertEqual((stats.notification_quantity_mismatches,
                          stats.notification_quantity_matches), (1, 1))
        self.assertEqual(stats.delete_existing, 1)
        self.assertFalse(report.ready)

    def test_ask_price_mismatch_keeps_quantity_evidence_and_receipt_order(self):
        values = [
            payload(1, 100.50, 1, 1, "2026-09-21T22:40:25.400000Z"),
            payload(1, 100.75, 8, 8, "2026-09-21T22:40:25.300000Z"),
            payload(10, 100.75, 8, 8, "2026-09-21T22:40:25.200000Z"),
            payload(1, 100.50, 4, 4, "2026-09-21T22:40:25.100000Z"),
            payload(10, 100.50, 4, 4, "2026-09-21T22:40:25.000000Z"),
        ]
        self.write(rows_for(values))
        report = analyze_capture(self.capture)
        stats = report.volume_absolute
        self.assertEqual((stats.best_ask_mismatches, stats.best_ask_matches), (1, 1))
        self.assertEqual((stats.notification_quantity_mismatches,
                          stats.notification_quantity_matches), (0, 2))
        self.assertEqual(report.observations, 5)
        self.assertFalse(report.ready)

    def test_missing_truncated_duplicate_and_trailing_records_fail_closed(self):
        cases = []
        valid = rows_for()
        cases.append((valid[1:], "missing_metadata"))
        cases.append((valid[:-1], "missing_summary"))
        cases.append(([valid[0], valid[0], *valid[1:]], "unexpected_record"))
        cases.append(([*valid, {"secret": "never echoed"}], "trailing_records"))
        for rows, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.reason(rows), expected)

    def test_foreign_identity_sequence_gaps_and_contract_changes_fail(self):
        mutations = []
        foreign = rows_for(); foreign[1]["provider"] = "other"; mutations.append(foreign)
        gap = rows_for(); gap[1]["receipt_sequence"] = 2; mutations.append(gap)
        contract = rows_for(); contract[1]["contract"] = dict(CONTRACT, name="NQZ6"); mutations.append(contract)
        expected = ("identity_mismatch", "observation_identity_or_sequence",
                    "observation_identity_or_sequence")
        for rows, reason in zip(mutations, expected):
            with self.subTest(reason=reason):
                self.assertEqual(self.reason(rows), reason)

    def test_phase_order_receive_monotonicity_and_nonempty_post_ack_are_required(self):
        reversed_phase = rows_for([payload(), payload()], ["post_ack", "pre_ack"])
        times = rows_for([payload(), payload()])
        times[1]["received_at"] = "2026-09-21T22:40:02Z"
        times[2]["received_at"] = "2026-09-21T22:40:01Z"
        only_pre = rows_for([payload()], ["pre_ack"])
        for rows, expected in ((reversed_phase, "invalid_phase_order"),
                               (times, "receive_time_regression"),
                               (only_pre, "missing_post_ack_observations")):
            with self.subTest(expected=expected):
                self.assertEqual(self.reason(rows), expected)

    def test_summary_counts_ack_and_termination_are_verified(self):
        cases = []
        counts = rows_for(); counts[-1]["counts"]["accepted"] = 2; cases.append((counts, "summary_mismatch"))
        ack = rows_for(); ack[-1]["ack_received"] = False; cases.append((ack, "abnormal_termination"))
        stop = rows_for(); stop[-1]["termination_reason"] = "socket_closed"; cases.append((stop, "abnormal_termination"))
        for rows, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(self.reason(rows), expected)

    def test_negative_fractional_quantity_and_off_tick_price_are_rejected(self):
        for value in (payload(volume=-1), payload(current=1.5), payload(price=100.1)):
            with self.subTest(value=value):
                self.assertEqual(self.reason(rows_for([value])), "invalid_numeric_evidence")

    def test_declared_capture_limit_matches_observations_and_termination(self):
        over = rows_for([payload(), payload()])
        over[0]["max_total_observations"] = 1
        self.assertEqual(self.reason(over), "capture_limit_mismatch")
        short = rows_for([payload()])
        short[0]["max_total_observations"] = 2
        short[-1]["termination_reason"] = "max_events"
        self.assertEqual(self.reason(short), "capture_limit_mismatch")

    def test_observation_line_and_file_bounds_are_enforced(self):
        too_many = rows_for([payload()] * 10_001)
        self.assertEqual(self.reason(too_many), "observation_limit")
        with patch("pilot.depth_semantics.MAX_LINE_BYTES", 20):
            self.assertEqual(self.reason(rows_for()), "line_limit")
        with patch("pilot.depth_semantics.MAX_FILE_BYTES", 20):
            self.assertEqual(self.reason(rows_for()), "file_limit")

    def test_input_is_closed_and_cli_emits_only_sanitized_json(self):
        raw = ("\n".join(json.dumps(row) for row in rows_for()) + "\n").encode()

        class Tracked(io.BytesIO):
            was_closed = False
            def close(self):
                self.was_closed = True
                super().close()

        tracked = Tracked(raw)
        with patch("pathlib.Path.open", return_value=tracked):
            analyze_capture("ignored-secret-path")
        self.assertTrue(tracked.was_closed)

        self.write(rows_for())
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["--capture", str(self.capture)])
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(output.getvalue())["ok"])
        output = io.StringIO()
        with redirect_stdout(output):
            code = main(["--capture", str(self.capture) + "-secret"])
        failed = json.loads(output.getvalue())
        self.assertEqual((code, failed), (2, {"ok": False, "reason": "capture_unavailable"}))
        self.assertNotIn("secret", output.getvalue())


if __name__ == "__main__":
    unittest.main()

"""Offline tests for the standalone read-only ProjectX depth probe."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock, patch

from pilot.depth_probe import (
    MAX_BATCH_EVENTS,
    ProbeError,
    RECORD_SEPARATOR,
    capture_depth,
    main,
    reserve_output,
)
from pilot.projectx import ProjectX


CONTRACT = {"id": "CON.F.US.MNQ.Z26", "name": "MNQZ6", "tickSize": 0.25}
STAMP = "2026-09-18T20:00:00+00:00"


def depth(**overrides):
    value = {"timestamp": STAMP, "type": 1, "price": 25000.25, "volume": 4, "currentVolume": 3}
    value.update(overrides)
    return value


def record(message):
    return json.dumps(message, separators=(",", ":")) + RECORD_SEPARATOR


def gateway(payload, contract=CONTRACT["id"]):
    return {"type": 1, "target": "GatewayDepth", "arguments": [contract, payload]}


class FakeClient:
    def __init__(self, contract=CONTRACT, login_error=None, select_error=None):
        self.token = "test-token-never-written"
        self.contract = contract
        self.login_error = login_error
        self.select_error = select_error
        self.calls = []

    def login(self):
        self.calls.append("login")
        if self.login_error:
            raise self.login_error

    def select_mnq(self):
        self.calls.append("select_mnq")
        if self.select_error:
            raise self.select_error
        return self.contract


class FakeSocket:
    def __init__(self, frames=(), terminal=""):
        self.frames = list(frames)
        self.terminal = terminal
        self.sent = []
        self.closed = False
        self.timeouts = []

    def send(self, value):
        self.sent.append(value)

    def recv(self):
        if self.frames:
            value = self.frames.pop(0)
            if isinstance(value, BaseException):
                raise value
            return value
        if isinstance(self.terminal, BaseException):
            raise self.terminal
        return self.terminal

    def settimeout(self, value):
        self.timeouts.append(value)

    def close(self):
        self.closed = True


class Clock:
    def __init__(self):
        self.value = 0.0

    def __call__(self):
        return self.value


class AdvancingSocket(FakeSocket):
    def __init__(self, clock, frames):
        super().__init__(frames)
        self.clock = clock

    def recv(self):
        advance, value = self.frames.pop(0)
        self.clock.value += advance
        if isinstance(value, BaseException):
            raise value
        return value


class DepthProbeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old_cwd = Path.cwd()
        os.chdir(self.temp.name)
        self.addCleanup(os.chdir, self.old_cwd)
        self.output = Path("reports/depth-probe.jsonl")

    def read_rows(self):
        return [json.loads(line) for line in self.output.read_text(encoding="utf-8").splitlines()]

    def run_capture(self, socket, *, client=None, max_events=1000):
        ids = iter(("run-1", "connection-1"))
        return capture_depth(
            client=client or FakeClient(),
            output=self.output,
            seconds=60,
            max_events=max_events,
            socket_factory=lambda token: socket,
            id_factory=lambda: next(ids),
        )

    def test_handshake_preack_ack_and_postack_are_preserved_and_labeled(self):
        pre = gateway(depth(price=25000.0, ignored="do-not-persist"))
        ack = {"type": 3, "invocationId": "depth"}
        post = gateway(depth(price=25000.25))
        socket = FakeSocket([record({}) + record(pre) + record(ack) + record(post)])
        summary = self.run_capture(socket, max_events=2)

        self.assertEqual(summary["termination_reason"], "max_events")
        self.assertTrue(summary["ack_received"])
        self.assertEqual(summary["counts"], {"accepted": 2, "invalid": 0, "foreign": 0, "pre_ack": 1})
        rows = self.read_rows()
        self.assertRegex(rows[0]["probe_source_sha256"], r"^[0-9a-f]{64}$")
        self.assertEqual(rows[0]["code_identity_scope"], "pilot.depth_probe_source_only")
        observations = [row for row in rows if row["record_type"] == "depth_observation"]
        self.assertEqual([row["subscription_phase"] for row in observations], ["pre_ack", "post_ack"])
        self.assertEqual([row["receipt_sequence"] for row in observations], [1, 2])
        self.assertNotIn("ignored", json.dumps(rows))
        self.assertNotIn("test-token", self.output.read_text(encoding="utf-8"))
        invocation = json.loads(socket.sent[1].rstrip(RECORD_SEPARATOR))
        self.assertEqual(invocation, {"type": 1, "invocationId": "depth", "target": "SubscribeContractMarketDepth", "arguments": [CONTRACT["id"]]})
        self.assertTrue(socket.closed)

    def test_partial_and_multiple_signalr_frames_are_processed(self):
        combined = record({}) + record({"type": 3, "invocationId": "depth"}) + record(gateway(depth()))
        socket = FakeSocket([combined[:7], combined[7:31], combined[31:]], terminal="")
        summary = self.run_capture(socket)
        self.assertEqual(summary["termination_reason"], "socket_closed")
        self.assertEqual(summary["counts"]["accepted"], 1)
        self.assertTrue(summary["ack_received"])

    def test_foreign_and_malformed_events_are_counted_without_raw_values(self):
        secret = "foreign-secret-contract"
        frames = [
            record({})
            + record(gateway(depth(), contract=secret))
            + record(gateway({"timestamp": "secret-timestamp"}))
            + record(gateway(depth(extra="secret-field")))
        ]
        summary = self.run_capture(FakeSocket(frames), max_events=3)
        self.assertEqual(summary["counts"], {"accepted": 1, "invalid": 1, "foreign": 1, "pre_ack": 1})
        saved = self.output.read_text(encoding="utf-8")
        self.assertNotIn(secret, saved)
        self.assertNotIn("secret-timestamp", saved)
        self.assertNotIn("secret-field", saved)

    def test_numeric_timestamp_and_type_bounds_reject_payloads(self):
        bad = [
            depth(timestamp="2026-09-18T20:00:00"),
            depth(price=float("inf")),
            depth(volume=True),
            depth(type=1001),
            {"timestamp": STAMP, "type": 1, "price": 1, "volume": 1},
        ]
        socket = FakeSocket([record({}) + record(gateway(bad))])
        summary = self.run_capture(socket, max_events=len(bad))
        self.assertEqual(summary["counts"]["invalid"], len(bad))
        self.assertEqual(summary["counts"]["accepted"], 0)

    def test_batch_bound_stops_before_iterating_or_writing_events(self):
        socket = FakeSocket([record({}) + record(gateway([{}] * (MAX_BATCH_EVENTS + 1)))])
        summary = self.run_capture(socket)
        self.assertEqual(summary["termination_reason"], "event_batch_limit")
        self.assertEqual(summary["total_observations"], 0)
        self.assertEqual(summary['batch_evidence']['largest_batch'], MAX_BATCH_EVENTS + 1)

    def test_large_startup_batch_reaches_ack_and_fresh_observations(self):
        batch = [depth(timestamp='0001-01-01T00:00:00Z')] * 3000
        socket = FakeSocket([record({}), record(gateway(batch)),
                             record({'type': 3, 'invocationId': 'depth'}), record(gateway(depth()))])
        summary = self.run_capture(socket, max_events=3001)
        self.assertTrue(summary['ack_received'])
        self.assertEqual(summary['counts']['accepted'], 3001)
        self.assertEqual(summary['counts']['pre_ack'], 3000)
        self.assertEqual(summary['batch_evidence'], {'largest_batch': 3000, 'unprocessed_in_batch': 0})
        self.assertTrue(socket.closed)

    def test_large_batch_cannot_overrun_total_budget(self):
        socket = FakeSocket([record({}), record(gateway([depth()] * 1500))])
        summary = self.run_capture(socket, max_events=100)
        self.assertEqual(summary['total_observations'], 100)
        self.assertEqual(summary['termination_reason'], 'max_events')
        self.assertFalse(summary['ack_received'])
        self.assertEqual(summary['batch_evidence']['unprocessed_in_batch'], 1400)

    def test_batch_processing_obeys_deadline(self):
        clock = Clock()
        socket = FakeSocket([record({}), record({'type': 3, 'invocationId': 'depth'}),
                             record(gateway([depth()] * 1500))])
        from pilot.depth_probe import _sanitize_depth
        def slow(payload):
            clock.value += 31
            return _sanitize_depth(payload)
        with patch('pilot.depth_probe._sanitize_depth', side_effect=slow):
            summary = capture_depth(client=FakeClient(), output=self.output, seconds=60,
                                    max_events=2000, socket_factory=lambda token: socket, monotonic=clock)
        self.assertEqual(summary['termination_reason'], 'completed_duration')
        self.assertEqual(summary['counts']['accepted'], 2)
        self.assertEqual(summary['batch_evidence']['unprocessed_in_batch'], 1498)

    def test_handshake_and_ack_errors_are_conservative_and_sanitized(self):
        sentinel = "raw-server-secret"
        for frames, expected in (
            ([record({"unexpected": 1})], "protocol_error"),
            ([record({"error": None})], "handshake_rejected"),
            ([record({}) + record({"type": 3, "invocationId": "depth", "error": None, "detail": sentinel})], "subscription_rejected"),
        ):
            with self.subTest(expected=expected):
                output = self.output
                if output.exists():
                    output.unlink()
                summary = self.run_capture(FakeSocket(frames))
                self.assertEqual(summary["termination_reason"], expected)
                self.assertNotIn(sentinel, output.read_text(encoding="utf-8"))

    def test_handshake_ack_and_capture_deadlines_reject_late_frames(self):
        cases = (
            ([(11, TimeoutError())], "handshake_timeout", False),
            ([(11, record({}))], "handshake_timeout", False),
            ([(0, record({})), (16, TimeoutError())], "subscription_timeout", False),
            ([(0, record({})), (16, record({"type": 3, "invocationId": "depth"}))], "subscription_timeout", False),
            ([(0, record({}) + record({"type": 3, "invocationId": "depth"})), (61, record(gateway(depth())))], "completed_duration", True),
        )
        for frames, expected, ack in cases:
            with self.subTest(expected=expected, ack=ack):
                if self.output.exists():
                    self.output.unlink()
                clock = Clock()
                ids = iter(("run-1", "connection-1"))
                summary = capture_depth(
                    client=FakeClient(), output=self.output, seconds=60, max_events=10,
                    socket_factory=lambda token, c=clock, f=frames: AdvancingSocket(c, list(f)),
                    monotonic=clock, id_factory=lambda: next(ids),
                )
                self.assertEqual(summary["termination_reason"], expected)
                self.assertEqual(summary["ack_received"], ack)
                self.assertEqual(summary["counts"]["accepted"], 0)

    def test_received_message_and_partial_frame_limits_are_explicit(self):
        with patch("pilot.depth_probe.MAX_RECEIVED_MESSAGE_BYTES", 4):
            summary = self.run_capture(FakeSocket(["12345"]))
        self.assertEqual(summary["termination_reason"], "received_message_limit")
        self.output.unlink()
        with patch("pilot.depth_probe.MAX_PARTIAL_FRAME_BYTES", 4):
            summary = self.run_capture(FakeSocket(["12345"]))
        self.assertEqual(summary["termination_reason"], "partial_frame_limit")

    def test_output_is_reserved_before_auth_and_must_be_new_under_reports(self):
        client = FakeClient(login_error=RuntimeError("credential-secret"))
        summary = self.run_capture(FakeSocket(), client=client)
        self.assertEqual(summary["termination_reason"], "authentication_failed")
        self.assertTrue(self.output.exists())
        self.assertNotIn("credential-secret", self.output.read_text(encoding="utf-8"))
        with self.assertRaisesRegex(ProbeError, "output_exists"):
            capture_depth(client=FakeClient(), output=self.output, socket_factory=lambda token: FakeSocket())
        self.assertEqual(client.calls, ["login"])
        with self.assertRaisesRegex(ProbeError, "output_outside_reports"):
            reserve_output(Path("elsewhere.jsonl"))
        with self.assertRaisesRegex(ProbeError, "invalid_output_path"):
            reserve_output(Path("reports") / "nested" / "probe.jsonl")

    def test_socket_closes_and_summary_is_written_on_interrupt_and_receive_error(self):
        for terminal, expected in ((KeyboardInterrupt(), "interrupted"), (RuntimeError("socket-secret"), "socket_receive_error")):
            with self.subTest(expected=expected):
                if self.output.exists():
                    self.output.unlink()
                socket = FakeSocket([record({})], terminal=terminal)
                summary = self.run_capture(socket)
                self.assertEqual(summary["termination_reason"], expected)
                self.assertTrue(socket.closed)
                self.assertEqual(self.read_rows()[-1]["record_type"], "summary")
                self.assertNotIn("socket-secret", self.output.read_text(encoding="utf-8"))

    def test_socket_close_failure_is_reported_after_cleanup_attempt(self):
        socket = FakeSocket([record({})], terminal="")
        socket.close = Mock(side_effect=RuntimeError("close-secret"))
        summary = self.run_capture(socket)
        self.assertEqual(summary["termination_reason"], "socket_close_failed")
        self.assertEqual(socket.close.call_count, 1)
        self.assertNotIn("close-secret", self.output.read_text(encoding="utf-8"))

    def test_actual_projectx_client_uses_only_login_and_contract_available(self):
        client = ProjectX(username="local-user", api_key="local-key")
        called = []
        def request(path, payload):
            called.append(path)
            if path == "Auth/loginKey":
                return {"success": True, "errorCode": 0, "token": "local-token"}
            if path == "Contract/available":
                return {"success": True, "errorCode": 0, "contracts": [{**CONTRACT, "activeContract": True, "symbolId": "F.US.MNQ", "tickValue": 0.5}]}
            self.fail(f"unexpected endpoint {path}")
        client._request = request
        summary = self.run_capture(FakeSocket([record({})], terminal=""), client=client)
        self.assertEqual(summary["termination_reason"], "socket_closed")
        self.assertEqual(called, ["Auth/loginKey", "Contract/available"])

    def test_invalid_provider_contract_identity_is_not_persisted(self):
        client = FakeClient(contract={"id": "secret/../../value", "name": "not-mnq", "tickSize": 0.25})
        summary = self.run_capture(FakeSocket(), client=client)
        self.assertEqual(summary["termination_reason"], "invalid_contract")
        self.assertNotIn("secret", self.output.read_text(encoding="utf-8"))

    def test_cli_without_connect_never_constructs_client_or_creates_output(self):
        with patch("pilot.depth_probe.ProjectX", side_effect=AssertionError("network client constructed")), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main([])
        self.assertEqual(caught.exception.code, 2)
        self.assertFalse(self.output.exists())

    def test_cli_and_api_limits_are_hard_bounded(self):
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--connect", "--seconds", "301"])
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            main(["--connect", "--max-events", "10001"])
        with self.assertRaises(ValueError):
            capture_depth(client=Mock(), output=self.output, seconds=0)
        self.assertFalse(self.output.exists())

    def test_cli_exit_zero_requires_ack_and_clean_post_ack_observation(self):
        base = {
            "termination_reason": "completed_duration", "ack_received": True,
            "counts": {"accepted": 1, "invalid": 0, "foreign": 0, "pre_ack": 0},
        }
        cases = (
            (base, 0),
            ({**base, "counts": {"accepted": 0, "invalid": 0, "foreign": 0, "pre_ack": 0}}, 1),
            ({**base, "counts": {"accepted": 0, "invalid": 1, "foreign": 0, "pre_ack": 0}}, 1),
            ({**base, "ack_received": False}, 1),
            ({**base, "counts": {"accepted": 1, "invalid": 0, "foreign": 0, "pre_ack": 1}}, 1),
        )
        for summary, expected in cases:
            with self.subTest(summary=summary):
                with patch("pilot.depth_probe.ProjectX"), patch("pilot.depth_probe.capture_depth", return_value=summary), patch("sys.stdout", new=io.StringIO()):
                    self.assertEqual(main(["--connect"]), expected)


if __name__ == "__main__":
    unittest.main()

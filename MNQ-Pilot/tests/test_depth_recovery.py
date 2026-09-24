"""Offline tests for the bounded standalone depth recovery diagnostic."""
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr
from unittest.mock import Mock, patch

from pilot.depth_probe import ProbeError, RECORD_SEPARATOR
from pilot.depth_recovery import main, run_recovery_diagnostic


CONTRACT = {"id": "CON.F.US.MNQ.Z26", "name": "MNQZ6", "tickSize": 0.25}
CONTRACT_META = {"id": CONTRACT["id"], "name": CONTRACT["name"], "tick_size": 0.25}


def record(message):
    return json.dumps(message, separators=(",", ":")) + RECORD_SEPARATOR


def depth(price=25000.25):
    return {"timestamp": "2026-09-18T20:00:00Z", "type": 1, "price": price,
            "volume": 4, "currentVolume": 3}


def gateway(payload):
    return {"type": 1, "target": "GatewayDepth", "arguments": [CONTRACT["id"], payload]}


class FakeClient:
    def __init__(self):
        self.token = None
        self.calls = []

    def login(self):
        self.calls.append("login")
        self.token = "local-test-token"

    def select_mnq(self):
        self.calls.append("select_mnq")
        return CONTRACT


class FakeSocket:
    def __init__(self, frames, terminal=""):
        self.frames = list(frames)
        self.terminal = terminal
        self.closed = False
        self.sent = []

    def send(self, value):
        self.sent.append(value)

    def recv(self):
        return self.frames.pop(0) if self.frames else self.terminal

    def settimeout(self, value):
        pass

    def close(self):
        self.closed = True


class Clock:
    def __init__(self, values):
        self.values = iter(values)

    def __call__(self):
        return next(self.values)


def summary(run, connection, reason, *, contract=CONTRACT_META, accepted=1, pre_ack=0,
            invalid=0, foreign=0, ack=True):
    return {
        "run_id": run, "connection_id": connection, "contract": contract,
        "termination_reason": reason, "ack_received": ack,
        "counts": {"accepted": accepted, "pre_ack": pre_ack,
                   "invalid": invalid, "foreign": foreign},
        "total_observations": accepted + invalid + foreign,
    }


class DepthRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.old_cwd = Path.cwd()
        os.chdir(self.temp.name)
        self.addCleanup(os.chdir, self.old_cwd)
        self.first = Path("reports/first.jsonl")
        self.second = Path("reports/second.jsonl")

    def test_good_recovery_interrupts_exact_prefix_and_reuses_authenticated_session(self):
        client = FakeClient()
        # The first receive also contains another complete SignalR record after
        # the interruption threshold; it must remain unprocessed.
        first_socket = FakeSocket([
            record({}) + record({"type": 3, "invocationId": "depth"})
            + record(gateway([depth(25000.25), depth(25000.50)]))
            + record(gateway(depth(25000.75)))
        ])
        second_socket = FakeSocket([
            record({}) + record({"type": 3, "invocationId": "depth"})
            + record(gateway(depth(25001.00)))
        ])
        ids = iter(("run-1", "connection-1", "run-2", "connection-2"))
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second,
            first_max_events=2, second_max_events=1, total_max_events=3,
            interrupt_after=2, first_socket_factory=lambda token: first_socket,
            second_socket_factory=lambda token: second_socket,
            id_factory=lambda: next(ids),
        )

        self.assertEqual(result["termination_reason"], "recovery_observed")
        self.assertTrue(result["planned_interruption_confirmed"])
        self.assertTrue(result["fresh_connection_recovery_observed"])
        self.assertEqual(client.calls, ["login", "select_mnq"])
        self.assertTrue(first_socket.closed and second_socket.closed)
        first_rows = [json.loads(line) for line in self.first.read_text().splitlines()]
        self.assertEqual(first_rows[-1]["termination_reason"], "planned_interruption")
        self.assertEqual(sum(row["record_type"] == "depth_observation" for row in first_rows), 2)
        self.assertNotIn("25000.75", self.first.read_text())
        self.assertEqual(first_rows[0]["planned_interrupt_after_post_ack"], 2)
        self.assertEqual(first_rows[0]["authentication_mode"], "login")
        second_rows = [json.loads(line) for line in self.second.read_text().splitlines()]
        self.assertEqual(second_rows[0]["authentication_mode"], "reuse_existing_session")
        self.assertEqual(second_rows[0]["contract_selection"], "pinned_exact_contract")
        self.assertNotEqual(result["first_leg"]["connection_id"], result["second_leg"]["connection_id"])

    def test_failed_first_leg_stops_before_second_connection(self):
        client = FakeClient()
        capture = Mock(return_value=summary("run-1", "connection-1", "socket_receive_error", ack=False))
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second, capture=capture
        )
        self.assertEqual(result["termination_reason"], "first_leg_unexpected_failure")
        self.assertFalse(result["planned_interruption_confirmed"])
        self.assertIsNone(result["second_leg"])
        self.assertEqual(capture.call_count, 1)

    def test_first_socket_close_failure_prevents_second_connection(self):
        client = FakeClient()
        first_socket = FakeSocket([
            record({}) + record({"type": 3, "invocationId": "depth"})
            + record(gateway(depth()))
        ])
        first_socket.close = Mock(side_effect=RuntimeError("close-secret"))
        second_factory = Mock()
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second,
            interrupt_after=1, first_socket_factory=lambda token: first_socket,
            second_socket_factory=second_factory,
        )
        self.assertEqual(result["termination_reason"], "first_leg_unexpected_failure")
        self.assertEqual(result["first_leg"]["termination_reason"], "socket_close_failed")
        second_factory.assert_not_called()
        self.assertNotIn("close-secret", self.first.read_text())

    def test_dirty_first_leg_cannot_validate_planned_interruption(self):
        for dirty in ("invalid", "foreign"):
            with self.subTest(dirty=dirty):
                suffix = dirty
                first = Path(f"reports/{suffix}-first.jsonl")
                second = Path(f"reports/{suffix}-second.jsonl")
                counts = {"invalid": 1} if dirty == "invalid" else {"foreign": 1}
                capture = Mock(return_value=summary(
                    "run-1", "connection-1", "planned_interruption",
                    accepted=1, **counts,
                ))
                client = FakeClient(); client.token = "existing-session"
                result = run_recovery_diagnostic(
                    client=client, first_output=first, second_output=second,
                    interrupt_after=1, capture=capture,
                )
                self.assertEqual(result["termination_reason"], "first_leg_unexpected_failure")
                self.assertEqual(capture.call_count, 1)

    def test_contract_drift_is_reported_and_not_promoted(self):
        drift = dict(CONTRACT_META, id="CON.F.US.MNQ.H27", name="MNQH7")
        capture = Mock(side_effect=(
            summary("run-1", "connection-1", "planned_interruption", accepted=3),
            summary("run-2", "connection-2", "max_events", contract=drift),
        ))
        client = FakeClient(); client.token = "existing-session"
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second,
            interrupt_after=3, capture=capture,
        )
        self.assertEqual(result["termination_reason"], "contract_drift")
        self.assertFalse(result["fresh_connection_recovery_observed"])

    def test_reused_local_identity_fails(self):
        capture = Mock(side_effect=(
            summary("run-1", "connection-1", "planned_interruption", accepted=3),
            summary("run-2", "connection-1", "max_events"),
        ))
        client = FakeClient(); client.token = "existing-session"
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second,
            interrupt_after=3, capture=capture,
        )
        self.assertEqual(result["termination_reason"], "connection_identity_reused")

    def test_unexpected_second_socket_close_fails_recovery(self):
        capture = Mock(side_effect=(
            summary("run-1", "connection-1", "planned_interruption", accepted=3),
            summary("run-2", "connection-2", "socket_closed", accepted=1),
        ))
        client = FakeClient(); client.token = "existing-session"
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second,
            interrupt_after=3, capture=capture,
        )
        self.assertEqual(result["termination_reason"], "second_leg_unexpected_failure")
        self.assertFalse(result["fresh_connection_recovery_observed"])

    def test_second_leg_uses_remaining_total_time_and_event_budgets(self):
        capture = Mock(side_effect=(
            summary("run-1", "connection-1", "planned_interruption", accepted=7, pre_ack=4),
            summary("run-2", "connection-2", "max_events", accepted=2),
        ))
        client = FakeClient(); client.token = "existing-session"
        result = run_recovery_diagnostic(
            client=client, first_output=self.first, second_output=self.second,
            first_seconds=9, second_seconds=9, total_seconds=10,
            first_max_events=8, second_max_events=8, total_max_events=9,
            interrupt_after=3, capture=capture, monotonic=Clock((0, 7)),
        )
        self.assertEqual(result["termination_reason"], "recovery_observed")
        second_call = capture.call_args_list[1].kwargs
        self.assertEqual(second_call["seconds"], 3)
        self.assertEqual(second_call["max_events"], 2)

    def test_all_destinations_are_reserved_before_authentication_and_closed_on_collision(self):
        self.second.parent.mkdir()
        self.second.write_text("existing", encoding="utf-8")
        client = FakeClient()
        with self.assertRaisesRegex(ProbeError, "output_exists"):
            run_recovery_diagnostic(
                client=client, first_output=self.first, second_output=self.second
            )
        self.assertEqual(client.calls, [])
        with self.first.open("a", encoding="utf-8") as handle:
            handle.write("closed")

    def test_failure_cleanup_bounds_and_cli_connect_gate(self):
        client = FakeClient()
        handles = []
        def fail_capture(**kwargs):
            handles.append(kwargs["reserved_output"])
            raise ProbeError("output_write_failed")
        capture = Mock(side_effect=fail_capture)
        with self.assertRaisesRegex(ProbeError, "output_write_failed"):
            run_recovery_diagnostic(
                client=client, first_output=self.first, second_output=self.second,
                capture=capture,
            )
        self.assertTrue(handles[0].closed)
        for path in (self.first, self.second):
            with path.open("a", encoding="utf-8") as handle:
                handle.write("closed")
        with self.assertRaises(ValueError):
            run_recovery_diagnostic(
                client=client, first_output="reports/new-first.jsonl",
                second_output="reports/new-second.jsonl", total_seconds=1,
            )
        with self.assertRaises(ValueError):
            run_recovery_diagnostic(
                client=client, first_output="reports/event-first.jsonl",
                second_output="reports/event-second.jsonl",
                total_max_events=2, interrupt_after=2,
            )
        with patch("pilot.depth_recovery.ProjectX", side_effect=AssertionError("client constructed")), \
                redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as caught:
            main([])
        self.assertEqual(caught.exception.code, 2)


if __name__ == "__main__":
    unittest.main()

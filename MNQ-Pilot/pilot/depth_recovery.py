"""Bounded two-connection ProjectX depth recovery diagnostic.

This standalone diagnostic records two sanitized captures.  It intentionally
closes the first socket only after acknowledgement and clean post-ack data, then
opens one fresh socket with the same authenticated client and exact contract.
It does not implement production reconnect behavior or reconstruct a book.
"""
from __future__ import annotations

import argparse
import json
import time

from .depth_probe import MAX_EVENTS, MAX_SECONDS, ProbeError, capture_depth, reserve_output
from .projectx import ProjectX


SCHEMA_VERSION = 1
MAX_TOTAL_SECONDS = MAX_SECONDS * 2
MAX_TOTAL_EVENTS = MAX_EVENTS * 2


def _close_reserved(handle):
    if handle is None or handle.closed:
        return
    try:
        handle.close()
    except Exception:
        raise ProbeError("output_close_failed") from None


def _leg(summary):
    if summary is None:
        return None
    counts = summary.get("counts") if isinstance(summary, dict) else None
    return {
        "run_id": summary.get("run_id") if isinstance(summary, dict) else None,
        "connection_id": summary.get("connection_id") if isinstance(summary, dict) else None,
        "contract": summary.get("contract") if isinstance(summary, dict) else None,
        "ack_received": summary.get("ack_received") if isinstance(summary, dict) else False,
        "counts": counts,
        "total_observations": summary.get("total_observations") if isinstance(summary, dict) else None,
        "termination_reason": summary.get("termination_reason") if isinstance(summary, dict) else "invalid_summary",
    }


def _clean_post_ack(summary, minimum):
    if not isinstance(summary, dict) or summary.get("ack_received") is not True:
        return False
    counts = summary.get("counts")
    return (
        isinstance(counts, dict)
        and type(counts.get("accepted")) is int
        and type(counts.get("pre_ack")) is int
        and counts.get("invalid") == 0
        and counts.get("foreign") == 0
        and counts["accepted"] - counts["pre_ack"] >= minimum
    )


def _result(reason, first, second, *, planned, recovered, limits):
    return {
        "schema_version": SCHEMA_VERSION,
        "diagnostic": "standalone_depth_recovery",
        "termination_reason": reason,
        "planned_interruption_confirmed": planned,
        "fresh_connection_recovery_observed": recovered,
        "first_leg": _leg(first),
        "second_leg": _leg(second),
        "limits": limits,
        "snapshot_completeness": "unverified",
        "provider_continuity": "not_claimed",
        "production_auto_recovery": "not_implemented_or_tested",
        "book_reconstruction": "not_performed",
    }


def run_recovery_diagnostic(
    *,
    client,
    first_output="reports/depth-recovery-first.jsonl",
    second_output="reports/depth-recovery-second.jsonl",
    first_seconds=60,
    second_seconds=60,
    total_seconds=120,
    first_max_events=MAX_EVENTS,
    second_max_events=MAX_EVENTS,
    total_max_events=MAX_TOTAL_EVENTS,
    interrupt_after=100,
    first_socket_factory=None,
    second_socket_factory=None,
    monotonic=time.monotonic,
    capture=capture_depth,
    id_factory=None,
):
    """Run exactly two sequential bounded captures without a reconnect loop."""
    for value, high, label in (
        (first_seconds, MAX_SECONDS, "first_seconds"),
        (second_seconds, MAX_SECONDS, "second_seconds"),
        (total_seconds, MAX_TOTAL_SECONDS, "total_seconds"),
        (first_max_events, MAX_EVENTS, "first_max_events"),
        (second_max_events, MAX_EVENTS, "second_max_events"),
        (total_max_events, MAX_TOTAL_EVENTS, "total_max_events"),
        (interrupt_after, MAX_EVENTS, "interrupt_after"),
    ):
        if type(value) is not int or not 1 <= value <= high:
            raise ValueError(f"{label} out of range")
    if (
        total_seconds < 2
        or total_max_events < 2
        or interrupt_after > min(first_max_events, total_max_events - 1)
    ):
        raise ValueError("total or interruption budget is too small")

    # Reserve both destinations before authentication.  A failed second
    # reservation closes the first reservation but deliberately leaves the
    # exclusively created path in place rather than deleting evidence.
    first_handle = reserve_output(first_output)
    second_handle = None
    try:
        second_handle = reserve_output(second_output)
    except Exception:
        _close_reserved(first_handle)
        raise

    started = monotonic()
    deadline = started + total_seconds
    limits = {
        "first_seconds": first_seconds,
        "second_seconds": second_seconds,
        "total_seconds": total_seconds,
        "first_max_observations": first_max_events,
        "second_max_observations": second_max_events,
        "total_max_observations": total_max_events,
        "interrupt_after_post_ack": interrupt_after,
    }
    common = {"client": client, "monotonic": monotonic}
    if id_factory is not None:
        common["id_factory"] = id_factory

    first = None
    second = None
    try:
        first = capture(
            **common,
            output=first_output,
            reserved_output=first_handle,
            seconds=min(first_seconds, total_seconds - 1),
            max_events=min(first_max_events, total_max_events - 1),
            socket_factory=first_socket_factory,
            planned_interrupt_after=interrupt_after,
        )
        planned = (
            first.get("termination_reason") == "planned_interruption"
            and _clean_post_ack(first, interrupt_after)
        )
        if not planned:
            _close_reserved(second_handle)
            return _result("first_leg_unexpected_failure", first, None, planned=False, recovered=False, limits=limits)

        contract = first.get("contract")
        if not isinstance(contract, dict):
            _close_reserved(second_handle)
            return _result("first_leg_contract_missing", first, None, planned=True, recovered=False, limits=limits)
        first_token = getattr(client, "token", None)
        if not first_token:
            _close_reserved(second_handle)
            return _result("authenticated_session_missing", first, None, planned=True, recovered=False, limits=limits)

        remaining_seconds = int(deadline - monotonic())
        used_events = first.get("total_observations")
        if type(used_events) is not int or used_events < 0:
            _close_reserved(second_handle)
            return _result("first_leg_invalid_summary", first, None, planned=True, recovered=False, limits=limits)
        remaining_events = total_max_events - used_events
        if remaining_seconds < 1 or remaining_events < 1:
            _close_reserved(second_handle)
            return _result("total_budget_exhausted", first, None, planned=True, recovered=False, limits=limits)

        second = capture(
            **common,
            output=second_output,
            reserved_output=second_handle,
            seconds=min(second_seconds, remaining_seconds),
            max_events=min(second_max_events, remaining_events),
            socket_factory=second_socket_factory,
            authenticate=False,
            pinned_contract=contract,
        )
        same_session = getattr(client, "token", None) == first_token
        same_contract = second.get("contract") == contract
        fresh_identity = (
            second.get("run_id") != first.get("run_id")
            and second.get("connection_id") != first.get("connection_id")
        )
        normal_second_stop = second.get("termination_reason") in {"completed_duration", "max_events"}
        recovered = (
            same_session
            and same_contract
            and fresh_identity
            and normal_second_stop
            and _clean_post_ack(second, 1)
        )
        if not same_session:
            reason = "authenticated_session_changed"
        elif not same_contract:
            reason = "contract_drift"
        elif not fresh_identity:
            reason = "connection_identity_reused"
        elif not recovered:
            reason = "second_leg_unexpected_failure"
        else:
            reason = "recovery_observed"
        return _result(reason, first, second, planned=True, recovered=recovered, limits=limits)
    finally:
        _close_reserved(first_handle)
        _close_reserved(second_handle)


def _bounded_int(name, low, high):
    def parse(value):
        try:
            number = int(value)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{name} must be an integer") from None
        if not low <= number <= high:
            raise argparse.ArgumentTypeError(f"{name} must be between {low} and {high}")
        return number
    return parse


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run a bounded standalone ProjectX depth recovery diagnostic")
    parser.add_argument("--first-output", default="reports/depth-recovery-first.jsonl")
    parser.add_argument("--second-output", default="reports/depth-recovery-second.jsonl")
    parser.add_argument("--first-seconds", type=_bounded_int("first-seconds", 1, MAX_SECONDS), default=60)
    parser.add_argument("--second-seconds", type=_bounded_int("second-seconds", 1, MAX_SECONDS), default=60)
    parser.add_argument("--total-seconds", type=_bounded_int("total-seconds", 2, MAX_TOTAL_SECONDS), default=120)
    parser.add_argument("--first-max-events", type=_bounded_int("first-max-events", 1, MAX_EVENTS), default=MAX_EVENTS)
    parser.add_argument("--second-max-events", type=_bounded_int("second-max-events", 1, MAX_EVENTS), default=MAX_EVENTS)
    parser.add_argument("--total-max-events", type=_bounded_int("total-max-events", 2, MAX_TOTAL_EVENTS), default=MAX_TOTAL_EVENTS)
    parser.add_argument("--interrupt-after", type=_bounded_int("interrupt-after", 1, MAX_EVENTS), default=100)
    parser.add_argument("--connect", action="store_true", help="explicitly permit local authentication and two bounded market connections")
    args = parser.parse_args(argv)
    if not args.connect:
        parser.error("--connect is required before authentication")
    try:
        result = run_recovery_diagnostic(
            client=ProjectX(),
            first_output=args.first_output,
            second_output=args.second_output,
            first_seconds=args.first_seconds,
            second_seconds=args.second_seconds,
            total_seconds=args.total_seconds,
            first_max_events=args.first_max_events,
            second_max_events=args.second_max_events,
            total_max_events=args.total_max_events,
            interrupt_after=args.interrupt_after,
        )
    except ProbeError as error:
        parser.error(str(error))
    except ValueError as error:
        parser.error(str(error))
    except Exception:
        parser.error("depth_recovery_failed")
    print(json.dumps(result, separators=(",", ":"), ensure_ascii=True))
    return 0 if result["fresh_connection_recovery_observed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())

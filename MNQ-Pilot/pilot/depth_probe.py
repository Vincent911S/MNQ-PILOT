"""Bounded, read-only ProjectX market-depth diagnostic.

This module records sanitized provider observations.  It deliberately does not
reconstruct a book or interpret depth event types or quantity fields.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import time
import uuid

from .projectx import ProjectX


SCHEMA_VERSION = 1
MARKET_URL = "wss://rtc.topstepx.com/hubs/market"
RECORD_SEPARATOR = "\x1e"
HANDSHAKE_TIMEOUT = 10.0
ACK_TIMEOUT = 15.0
KEEPALIVE_INTERVAL = 10.0
MAX_SECONDS = 300
MAX_EVENTS = 10_000
MAX_BATCH_EVENTS = MAX_EVENTS
MAX_RECEIVED_MESSAGE_BYTES = 1_048_576
MAX_PARTIAL_FRAME_BYTES = MAX_RECEIVED_MESSAGE_BYTES
MAX_TIMESTAMP_LENGTH = 64

_CONTRACT_ID = re.compile(r"CON\.F\.US\.MNQ\.[HMUZ]\d{2}\Z", re.IGNORECASE)
_CONTRACT_NAME = re.compile(r"MNQ[HMUZ]\d{1,2}\Z", re.IGNORECASE)


class ProbeError(RuntimeError):
    """A sanitized, expected diagnostic failure."""


class _StopCapture(Exception):
    def __init__(self, reason):
        self.reason = reason


def _utc_text(value: datetime) -> str:
    if not isinstance(value, datetime) or value.tzinfo is None:
        raise ProbeError("clock_error")
    return value.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _provider_time(value) -> str:
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_TIMESTAMP_LENGTH:
        raise ValueError
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise ValueError from None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError
    return parsed.astimezone(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def _number(value, *, limit):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError
    if not math.isfinite(value) or abs(value) > limit:
        raise ValueError
    return value


def _sanitize_depth(payload):
    if not isinstance(payload, dict):
        raise ValueError
    # All five fields are required.  An omitted field may represent an event
    # category whose semantics are not yet known, so it is counted as invalid
    # rather than guessed into a reset, delete, or quantity mutation.
    required = ("timestamp", "type", "price", "volume", "currentVolume")
    if any(name not in payload for name in required):
        raise ValueError
    event_type = payload["type"]
    if isinstance(event_type, bool) or type(event_type) is not int or not -1000 <= event_type <= 1000:
        raise ValueError
    return {
        "timestamp": _provider_time(payload["timestamp"]),
        "type": event_type,
        "price": _number(payload["price"], limit=1_000_000_000),
        "volume": _number(payload["volume"], limit=1_000_000_000_000),
        "currentVolume": _number(payload["currentVolume"], limit=1_000_000_000_000),
    }


def _contract_metadata(contract):
    if not isinstance(contract, dict):
        raise ProbeError("invalid_contract")
    contract_id = contract.get("id")
    name = contract.get("name")
    tick = contract.get("tickSize")
    if (
        not isinstance(contract_id, str)
        or not _CONTRACT_ID.fullmatch(contract_id)
        or not isinstance(name, str)
        or not _CONTRACT_NAME.fullmatch(name)
        or isinstance(tick, bool)
        or not isinstance(tick, (int, float))
        or not math.isfinite(tick)
        or tick != 0.25
    ):
        raise ProbeError("invalid_contract")
    return {"id": contract_id, "name": name, "tick_size": tick}


def _pinned_contract_metadata(contract):
    if not isinstance(contract, dict) or set(contract) != {"id", "name", "tick_size"}:
        raise ProbeError("invalid_contract")
    return _contract_metadata({
        "id": contract.get("id"),
        "name": contract.get("name"),
        "tickSize": contract.get("tick_size"),
    })


def reserve_output(output: str | Path):
    """Open a new JSONL file inside the current working directory's reports tree."""
    report_root = (Path.cwd() / "reports").resolve()
    try:
        report_root.mkdir(exist_ok=True)
    except OSError:
        raise ProbeError("output_unavailable") from None
    candidate = Path(output)
    if not candidate.is_absolute():
        candidate = Path.cwd() / candidate
    candidate = candidate.resolve()
    try:
        candidate.relative_to(report_root)
    except ValueError:
        raise ProbeError("output_outside_reports") from None
    if candidate == report_root or candidate.suffix.lower() != ".jsonl":
        raise ProbeError("invalid_output_path")
    # Do not create nested directories or follow an existing destination.  The
    # x mode reserves the path before any authentication can occur.
    if candidate.parent != report_root:
        raise ProbeError("invalid_output_path")
    try:
        return candidate.open("x", encoding="utf-8", newline="\n")
    except FileExistsError:
        raise ProbeError("output_exists") from None
    except OSError:
        raise ProbeError("output_unavailable") from None


def _default_socket(token):
    try:
        import websocket
    except ImportError:
        raise ProbeError("websocket_dependency_missing") from None
    # websocket-client tracing is process-global and could expose the
    # Authorization header.  Explicitly disable it for this diagnostic.
    websocket.enableTrace(False)
    try:
        return websocket.create_connection(
            MARKET_URL,
            header={"Authorization": "Bearer " + token},
            timeout=10,
            enable_multithread=True,
        )
    except Exception:
        raise ProbeError("socket_connect_failed") from None


def _write_line(handle, value):
    handle.write(json.dumps(value, separators=(",", ":"), ensure_ascii=True) + "\n")
    handle.flush()


def _probe_source_sha256():
    try:
        return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    except OSError:
        raise ProbeError("code_identity_unavailable") from None


def capture_depth(
    *,
    client,
    output,
    seconds=60,
    max_events=1000,
    socket_factory=None,
    monotonic=time.monotonic,
    utcnow=lambda: datetime.now(timezone.utc),
    id_factory=lambda: str(uuid.uuid4()),
    reserved_output=None,
    authenticate=True,
    pinned_contract=None,
    planned_interrupt_after=None,
):
    """Run one bounded connection and return its sanitized summary.

    ``seconds`` is the whole-attempt deadline, including authentication,
    contract discovery, WebSocket setup, handshake, acknowledgement, and
    capture.  Blocking REST and connect calls use their own bounded timeouts and
    can overshoot this deadline by at most their current call timeout.
    """
    if type(seconds) is not int or not 1 <= seconds <= MAX_SECONDS:
        raise ValueError("seconds out of range")
    if type(max_events) is not int or not 1 <= max_events <= MAX_EVENTS:
        raise ValueError("max_events out of range")
    if type(authenticate) is not bool:
        raise ValueError("authenticate must be a boolean")
    if planned_interrupt_after is not None and (
        type(planned_interrupt_after) is not int or not 1 <= planned_interrupt_after <= max_events
    ):
        raise ValueError("planned_interrupt_after out of range")

    handle = reserved_output if reserved_output is not None else reserve_output(output)
    started = monotonic()
    deadline = started + seconds
    run_id = id_factory()
    connection_id = id_factory()
    counts = {"accepted": 0, "invalid": 0, "foreign": 0, "pre_ack": 0}
    batch_evidence = {"largest_batch": 0, "unprocessed_in_batch": 0}
    ack_received = False
    observed = 0
    reason = "internal_error"
    ws = None
    contract_meta = None

    try:
        if authenticate:
            try:
                client.login()
            except KeyboardInterrupt:
                raise _StopCapture("interrupted") from None
            except Exception:
                raise _StopCapture("authentication_failed") from None
        elif not getattr(client, "token", None):
            raise _StopCapture("authentication_missing")
        if monotonic() >= deadline:
            raise _StopCapture("setup_timeout")
        try:
            contract_meta = (
                _pinned_contract_metadata(pinned_contract)
                if pinned_contract is not None
                else _contract_metadata(client.select_mnq())
            )
        except KeyboardInterrupt:
            raise _StopCapture("interrupted") from None
        except ProbeError as error:
            raise _StopCapture(str(error)) from None
        except Exception:
            raise _StopCapture("contract_selection_failed") from None
        if monotonic() >= deadline:
            raise _StopCapture("setup_timeout")

        metadata = {
            "record_type": "metadata",
            "schema_version": SCHEMA_VERSION,
            "provider": "projectx",
            "run_id": run_id,
            "connection_id": connection_id,
            "started_at": _utc_text(utcnow()),
            "contract": contract_meta,
            "requested_seconds": seconds,
            "max_total_observations": max_events,
            "max_batch_events": MAX_BATCH_EVENTS,
            "max_frame_bytes": MAX_PARTIAL_FRAME_BYTES,
            "probe_source_sha256": _probe_source_sha256(),
            "code_identity_scope": "pilot.depth_probe_source_only",
            "receipt_sequence_semantics": "local_payload_observation_order_not_exchange_sequence",
            "received_at_semantics": "application_socket_receive_time_utc",
            "depth_entitlement": "unverified",
            "snapshot_completeness": "unverified",
            "provider_continuity": "unverified",
            "book_reconstruction": "not_performed",
            "field_semantics": "raw_provider_numeric_observations_not_interpreted",
            "duration_scope": "whole_attempt_deadline_with_bounded_blocking_call_overshoot",
            "received_message_limit_scope": "application_buffer_after_websocket_recv_returns",
            "planned_interrupt_after_post_ack": planned_interrupt_after,
            "authentication_mode": "login" if authenticate else "reuse_existing_session",
            "contract_selection": "pinned_exact_contract" if pinned_contract is not None else "discovered_active_mnq",
        }
        _write_line(handle, metadata)

        try:
            ws = (socket_factory or _default_socket)(client.token)
        except KeyboardInterrupt:
            raise _StopCapture("interrupted") from None
        except ProbeError as error:
            raise _StopCapture(str(error)) from None
        except Exception:
            raise _StopCapture("socket_connect_failed") from None
        if monotonic() >= deadline:
            raise _StopCapture("setup_timeout")

        try:
            ws.send('{"protocol":"json","version":1}' + RECORD_SEPARATOR)
        except Exception:
            raise _StopCapture("socket_send_error") from None

        buffer = ""
        handshaken = False
        handshake_deadline = min(deadline, monotonic() + HANDSHAKE_TIMEOUT)
        ack_deadline = None
        last_keepalive = monotonic()
        while True:
            now = monotonic()
            if now >= deadline:
                reason = "handshake_timeout" if not handshaken else "subscription_timeout" if not ack_received else "completed_duration"
                break
            if not handshaken and now >= handshake_deadline:
                reason = "handshake_timeout"
                break
            if handshaken and not ack_received and now >= ack_deadline:
                reason = "subscription_timeout"
                break
            if now - last_keepalive >= KEEPALIVE_INTERVAL:
                try:
                    ws.send('{"type":6}' + RECORD_SEPARATOR)
                except Exception:
                    reason = "socket_send_error"
                    break
                last_keepalive = now
            try:
                if hasattr(ws, "settimeout"):
                    ws.settimeout(max(0.01, min(1.0, deadline - now)))
                raw = ws.recv()
            except KeyboardInterrupt:
                reason = "interrupted"
                break
            except (TimeoutError,):
                continue
            except Exception as error:
                # websocket-client's timeout class is intentionally recognized
                # without retaining or printing any exception text.
                if error.__class__.__name__ == "WebSocketTimeoutException":
                    continue
                reason = "socket_receive_error"
                break
            if not raw:
                reason = "socket_closed"
                break
            received_at = _utc_text(utcnow())
            received_mono = monotonic()
            if not handshaken and received_mono >= handshake_deadline:
                reason = "handshake_timeout"
                break
            if handshaken and not ack_received and received_mono >= ack_deadline:
                reason = "subscription_timeout"
                break
            if received_mono >= deadline:
                reason = "handshake_timeout" if not handshaken else "subscription_timeout" if not ack_received else "completed_duration"
                break
            if isinstance(raw, bytes):
                if len(raw) > MAX_RECEIVED_MESSAGE_BYTES:
                    reason = "received_message_limit"
                    break
                try:
                    raw = raw.decode("utf-8")
                except UnicodeDecodeError:
                    reason = "protocol_error"
                    break
            elif not isinstance(raw, str):
                reason = "protocol_error"
                break
            elif len(raw.encode("utf-8")) > MAX_RECEIVED_MESSAGE_BYTES:
                reason = "received_message_limit"
                break
            buffer += raw
            if len(buffer.encode("utf-8")) > MAX_PARTIAL_FRAME_BYTES and RECORD_SEPARATOR not in buffer:
                reason = "partial_frame_limit"
                break
            while RECORD_SEPARATOR in buffer:
                item, buffer = buffer.split(RECORD_SEPARATOR, 1)
                if not item:
                    continue
                if len(item.encode("utf-8")) > MAX_PARTIAL_FRAME_BYTES:
                    reason = "frame_limit"
                    break
                try:
                    message = json.loads(item)
                except (json.JSONDecodeError, UnicodeError):
                    reason = "protocol_error"
                    break
                if not isinstance(message, dict):
                    reason = "protocol_error"
                    break
                if not handshaken:
                    # The SignalR JSON handshake success response is exactly {}.
                    # Any error key, including a null value, is a rejection.
                    if message != {}:
                        reason = "handshake_rejected" if "error" in message else "protocol_error"
                        break
                    handshaken = True
                    invocation = {
                        "type": 1,
                        "invocationId": "depth",
                        "target": "SubscribeContractMarketDepth",
                        "arguments": [contract_meta["id"]],
                    }
                    try:
                        ws.send(json.dumps(invocation, separators=(",", ":")) + RECORD_SEPARATOR)
                    except Exception:
                        reason = "socket_send_error"
                        break
                    ack_deadline = min(deadline, monotonic() + ACK_TIMEOUT)
                    continue
                message_type = message.get("type")
                if type(message_type) is int and message_type == 3 and message.get("invocationId") == "depth":
                    if "error" in message:
                        reason = "subscription_rejected"
                        break
                    ack_received = True
                    continue
                if type(message_type) is int and message_type == 7:
                    reason = "server_closed"
                    break
                if type(message_type) is not int or message_type != 1 or message.get("target") != "GatewayDepth":
                    continue
                args = message.get("arguments")
                if not isinstance(args, list) or len(args) != 2:
                    observed += 1
                    counts["invalid"] += 1
                else:
                    payloads = args[1] if isinstance(args[1], list) else [args[1]]
                    batch_evidence["largest_batch"] = max(batch_evidence["largest_batch"], len(payloads))
                    if len(payloads) > MAX_BATCH_EVENTS:
                        batch_evidence["unprocessed_in_batch"] = len(payloads)
                        reason = "event_batch_limit"
                        break
                    if args[0] != contract_meta["id"]:
                        amount = min(len(payloads), max_events - observed)
                        batch_evidence["unprocessed_in_batch"] = len(payloads) - amount
                        observed += amount
                        counts["foreign"] += amount
                    else:
                        for index, payload in enumerate(payloads):
                            if observed >= max_events:
                                batch_evidence["unprocessed_in_batch"] = len(payloads) - index
                                break
                            now = monotonic()
                            if now >= deadline or (not ack_received and now >= ack_deadline):
                                batch_evidence["unprocessed_in_batch"] = len(payloads) - index
                                reason = "completed_duration" if ack_received else "subscription_timeout"
                                break
                            observed += 1
                            try:
                                clean = _sanitize_depth(payload)
                            except (ValueError, TypeError, OverflowError):
                                counts["invalid"] += 1
                                continue
                            phase = "post_ack" if ack_received else "pre_ack"
                            counts["accepted"] += 1
                            if not ack_received:
                                counts["pre_ack"] += 1
                            _write_line(handle, {
                                "record_type": "depth_observation",
                                "schema_version": SCHEMA_VERSION,
                                "provider": "projectx",
                                "run_id": run_id,
                                "connection_id": connection_id,
                                "contract": contract_meta,
                                "received_at": received_at,
                                "receipt_sequence": observed,
                                "sequence_semantics": "local_payload_observation_order_not_exchange_sequence",
                                "subscription_phase": phase,
                                "payload": clean,
                            })
                            if (
                                planned_interrupt_after is not None
                                and ack_received
                                and counts["accepted"] - counts["pre_ack"] >= planned_interrupt_after
                            ):
                                batch_evidence["unprocessed_in_batch"] = len(payloads) - index - 1
                                reason = "planned_interruption"
                                break
                if reason != "internal_error":
                    break
                if observed >= max_events:
                    reason = "max_events"
                    break
            if reason != "internal_error":
                break
            if len(buffer.encode("utf-8")) > MAX_PARTIAL_FRAME_BYTES:
                reason = "partial_frame_limit"
                break
    except _StopCapture as stopped:
        reason = stopped.reason
    except KeyboardInterrupt:
        reason = "interrupted"
    except Exception:
        reason = "internal_error"
    finally:
        if ws is not None:
            try:
                ws.close()
            except Exception:
                reason = "socket_close_failed"
    return _finish(
        handle, run_id, connection_id, ack_received, counts, observed, reason,
        utcnow, batch_evidence, contract_meta,
    )


def _finish(handle, run_id, connection_id, ack_received, counts, observed, reason, utcnow, batch_evidence, contract):
    try:
        summary = {
            "record_type": "summary",
            "schema_version": SCHEMA_VERSION,
            "provider": "projectx",
            "run_id": run_id,
            "connection_id": connection_id,
            "contract": contract,
            "finished_at": _utc_text(utcnow()),
            "ack_received": ack_received,
            "counts": dict(counts),
            "total_observations": observed,
            "batch_evidence": dict(batch_evidence),
            "termination_reason": reason,
            "depth_entitlement": "unverified",
            "snapshot_completeness": "unverified",
            "provider_continuity": "unverified",
            "book_reconstruction": "not_performed",
        }
        _write_line(handle, summary)
    except ProbeError:
        raise
    except Exception:
        raise ProbeError("output_write_failed") from None
    finally:
        try:
            handle.close()
        except Exception:
            raise ProbeError("output_close_failed") from None
    return summary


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
    parser = argparse.ArgumentParser(description="Capture bounded sanitized ProjectX depth observations")
    parser.add_argument("--seconds", type=_bounded_int("seconds", 1, MAX_SECONDS), default=60)
    parser.add_argument("--max-events", type=_bounded_int("max-events", 1, MAX_EVENTS), default=1000)
    parser.add_argument("--output", default="reports/depth-probe.jsonl")
    parser.add_argument("--connect", action="store_true", help="explicitly permit local authentication and one market connection")
    args = parser.parse_args(argv)
    if not args.connect:
        parser.error("--connect is required before authentication")
    try:
        summary = capture_depth(
            client=ProjectX(), output=args.output, seconds=args.seconds, max_events=args.max_events
        )
    except ProbeError as error:
        parser.error(str(error))
    except Exception:
        parser.error("depth_probe_failed")
    print(json.dumps(summary, separators=(",", ":"), ensure_ascii=True))
    counts = summary["counts"]
    diagnostic_succeeded = (
        summary["termination_reason"] in {"completed_duration", "max_events"}
        and summary["ack_received"]
        and counts["accepted"] > counts["pre_ack"]
        and counts["invalid"] == 0
        and counts["foreign"] == 0
    )
    return 0 if diagnostic_succeeded else 1


if __name__ == "__main__":
    raise SystemExit(main())

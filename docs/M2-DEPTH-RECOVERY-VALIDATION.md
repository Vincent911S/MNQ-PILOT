# M2 depth discrepancies and recovery validation

## Scope and roadmap position

September 23, 2026. This increment investigates the three discrepancies in
[the API-only capture](M2-API-DEPTH-VALIDATION.md) and adds a bounded, isolated
disconnect/resubscribe check. M1 remains accepted with documented limitations.
The roadmap's M2 bootstrap/recovery gate precedes production book integration
and derived order-flow features. M3 agent interfaces and later decision,
risk/execution and research phases have not been advanced by this work.

No trading, strategy, risk, order, dashboard or runtime database behavior is
changed. This diagnostic does not certify a complete book or production
automatic reconnect. Browser/API concurrent login is not required.

## Three discrepancy witnesses

Source: preserved `MNQ-Pilot/reports/depth-api-20260922T115953Z-ce639a53.jsonl`,
SHA-256 `88fa8f3a3004d4ab31c08a1b05b0624bac3fc7ce773fddad1334f5136c2dc317`.
The file was inspected read-only and its hash still matches. All three events
are post-ack. Sequence numbers below are local receipt order, not provider
sequence numbers. Times are UTC on September 22. The candidate book applies
absolute `volume`, with zero deleting a level. Best-price notifications are
comparison observations and never repair the candidate book.

| Notification | Candidate versus notification | Subsequent evidence |
| --- | --- | --- |
| 1562, best bid, event time 12:00:00.083994 | Bid 30776.75 has quantity 3 from update 1559; notification says 2. Prices agree. | Update 1575 sets quantity 2; notification 1578 agrees. Receipt time advances 48.311 ms. |
| 3438, best bid, event time 12:00:08.885509 | Bid 30777.25 has quantity 8 from update 3434; notification says 6. Prices agree. | Update 3447 deletes that level; notification 3455 moves to 30777.00, quantity 4, and agrees with the candidate. Receipt time advances 49.940 ms. The quantity 6 is not reproduced by the next update. |
| 7653, best ask, event time 12:00:42.436785 | Notification 30778.75, quantity 8, agrees at that level, but update 7651 left a lower ask 30778.50, quantity 1. | Update 7659 sets the lower ask to 4; notification 7661 names 30778.50, quantity 4, and agrees. Receipt time advances 50.239 ms. The lower level was updated, not removed. |

Each conflicting update and notification shares a receive timestamp; the
capture timestamps a received WebSocket message before iterating its contents.
This does not establish atomic provider updates or a common exchange snapshot.
For example, update 1575 has event time 12:00:00.133830 while the later-received
notification 1578 has 12:00:00.133828. Likewise 7659 has 12:00:42.485463 versus
7661 at 12:00:42.485461. Sorting provider timestamps would change receipt order
and is not justified by these observations.

**Finding:** all three next same-side best-price notifications agree with the
candidate again. The stream contains transient cross-category disagreements;
it is not an atomic ladder-plus-best snapshot at every payload boundary.
Asynchronous category generation/coalescing is a plausible explanation, not a
proven provider root cause. The saved sanitized fields cannot prove delivery
completeness or distinguish provider loss from undocumented category semantics.
No application trading defect is established. Do not subtract trade quantities,
sort timestamps, overwrite levels from best notifications, or hide discrepancies
to declare readiness. Absolute volume remains the best-supported hypothesis,
with full depth and continuity unknown.

## Controlled check: criteria defined before authentication

Use only the isolated diagnostic. Close competing API/browser connections;
enter credentials in the local launcher, never in chat. No Practice runner,
account/order endpoint or existing application database is involved. Preserve
all prior captures and backups; new reports must be exclusively created.

The check makes two bounded connections using one login and the same pinned MNQ
contract. After acknowledgement and a bounded number of post-ack observations,
close the first diagnostic socket intentionally. Only after its clean close,
acknowledgement and zero invalid/foreign observations, subscribe on a new socket
with a distinct local connection identity. There is no retry loop. Each leg has
its own evidence file; pre-ack startup events are not fresh flow.

Transport recovery passes only if the first leg records the planned interruption,
both legs have acknowledged subscriptions and nonempty valid post-ack data,
contract identity is unchanged, connection identities differ, both sockets close
successfully, and the second leg ends at its normal time/event bound. Unexpected
disconnect, timeout, invalid/foreign data, contract drift or cleanup failure is
a failed/inconclusive check, never a passed recovery. Startup Reset, sentinel
timestamps, phase counts, price/quantity comparisons and capture hashes must be
reported separately. A transport pass cannot establish snapshot completeness,
exchange continuity across the gap, or production automatic recovery.

The local launcher selects 100 post-ack observations before the planned close,
60 seconds per leg, 120 seconds overall and at most 10,000 observations per leg
(20,000 combined, including pre-ack/invalid/foreign observations). Setup is
inside the deadline; an in-progress REST/socket call may exceed it by its bounded
call timeout. Existing reports cannot be overwritten. The normal first-leg
termination is `planned_interruption`, not an unexpected connection failure.
The existing offline semantics analyzer intentionally continues rejecting that
termination as an ordinary completed capture; do not edit evidence to pass it.
The second normal capture can use that analyzer unchanged.

Implemented boundaries: `pilot/depth_recovery.py` coordinates only the diagnostic;
`pilot/depth_probe.py` owns each socket and sanitized capture. Tests cover the
new coordinator and the three discrepancy patterns without changing book rules.

## Verification status

Reviewed implementation: **413 passed / 0 failed / 0 errored / 0 skipped**,
Windows Python 3.12.10, offline network-guarded runner, 10.716 seconds. This adds
13 tests (10 recovery, 3 discrepancy regression tests) to the prior 400.
Focused diagnostic/semantics suite: 43 passed. Existing capture aggregate results
and hash were reproduced unchanged. New exact-commit Windows/macOS CI is pending.
A new authenticated two-connection recovery run has not yet occurred. Do not
interpret this procedure or synthetic tests as live recovery evidence.
Authenticated macOS remains untested.

Changed files:
- `MNQ-Pilot/pilot/depth_probe.py`
- `MNQ-Pilot/pilot/depth_recovery.py`
- `MNQ-Pilot/tests/test_depth_recovery.py`
- `MNQ-Pilot/tests/test_depth_semantics.py`
- `docs/M2-DEPTH-RECOVERY-VALIDATION.md`
- `docs/SESSION-HANDOFF.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`

The ignored local launcher is `.local-backups/Run-M2-Depth-Recovery-Check.cmd`.
It collects credentials only in the local process and creates new capture,
result and source-hash manifest files. None of those artifacts are published.
Branch remains `codex/m2-depth-semantics`; no merge or history rewrite.

# M1 acceptance closeout

Started 2026-09-18, from application checkpoint
`be94d7ef3c8b6ba55d9c73de9293e2f5dc88a60a`.

Latest fix: the empty completed-minute tail rejection is now isolated; bounded
empty-tail retries pass 397 offline tests. Updated-code live recovery and parity
remain required; see the [fix record](M1-LIVE-VALIDATION-2026-09-21.md).

**Latest decision (2026-09-21): M1 NOT YET ACCEPTED.**
Prior status remains conditionally complete, with live validation pending.
[Live acceptance evidence](M1-LIVE-VALIDATION-2026-09-21.md) confirms visible live
candles, one successful handoff and nonempty replay parity. A second startup
failed validation at `tail_download`; the controlled socket interruption was
not triggered. Warmup reliability and automatic recovery remain open.

The user accepted the documented calendar/cache/diagnostic-readiness limitations
for bounded closeout if live validation passes. These scope decisions are closed;
the remaining live failure is not waived. Additional M2 work is paused.


The local follow-up `mnq-m1-deferred-live-validation` is scheduled for Sunday
September 20 at 12:05 HST / 18:05 New York, subject to app/host and provider
availability. It must pause after its first due attempt/notification. Credentials
stay local; unavailable credentials require a user setup step, not skipped gates.

Before M2 work depends on live prints, live bar emission, handoff or reconnect,
assess the deferred gate explicitly and stop if its uncertainty creates material
risk. The first M2 increment is offline depth schemas and capability evidence
only: no adapter or active data processing consumes those unverified paths.
Calendar limitations and cache/shared-quota dispositions listed below remain
documented limitations/open decisions; this exception does not certify them.
The baseline milestone-row tests pass; the broader startup proposal and subsequent
handoffs still contain requirements that must not be described as delivered.

## Acceptance evidence

| Requirement | Evidence in the current suite | Result / limit |
| --- | --- | --- |
| Contract and receipt identity | `test_market_data.py`, `test_recording_provenance.py` | Wrong contract/epoch rejected; atomic recording and legacy unknown handling tested. Local receipt sequence does not establish provider completeness. |
| Shared historical/live reconstruction | `test_history_startup.py`, `test_reconnect.py` | Cache/uncached feature equality, completed-minute handoff, missing history and cancellation tested. OHLC calculations remain approximate. |
| Deterministic feature/decision replay | `test_replay_bundle.py`, `test_acceptance_matrix.py` | Golden signals/fills/rejections and captured lifecycle parity pass. Synthetic evidence; ordinary legacy CSV is not a lifecycle replay. |
| Calendar and feature readiness | `test_readiness.py`, `test_calendar_policy.py`, `test_acceptance_matrix.py` | DST, weekends, rollover, missing intervals, stale data, unknown dates and synthetic shortened sessions tested. Actual holiday/expiry intervals remain unverified. |
| Bounded acquisition/cache | `test_history_plan.py`, `test_market_data.py` | Lookback/request/row/cache bounds and verified-closure reuse tested. No global multi-client quota coordination or automatic provider-revision refresh is claimed. |
| Reconnect and resource ownership | `test_connection_lifecycle.py`, `test_reconnect.py`, `test_resources.py` | Obsolete workers/epochs rejected, flat recovery disarmed, open position preserved, SQLite closed. Real provider recovery remains unobserved. |

Starting baseline run: **321 passed, 0 failed, 0 errored, 0 skipped**, Windows
Python 3.12.10, 10.781 seconds. The first sandbox attempt was blocked by Windows
temporary-directory permissions before a trustworthy suite result; the normal
permission run passed without suppressing cleanup errors. The log is ignored at
`MNQ-Pilot/reports/m1-closeout-tests.log`.

The starting application/test/workflow files matched the previously verified
implementation `2deed997c503c7b9e6a5b17d051963b6d1a8437a`.
[CI run 35390225734](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35390225734)
already passed all four Windows/macOS Python 3.11/3.12 jobs, each 321/0/0/0.
These are baseline results, not results for the new changes below.

Final closeout suite: **328 passed, 0 failed, 0 errored, 0 skipped**, Windows
Python 3.12.10, 10.779 seconds. Log:
`MNQ-Pilot/reports/m1-closeout-final-tests.log` (ignored).
Seven new tests cover acknowledgement ordering, rejection, timeout, both buffer
bounds, cancellation and the source-backed holiday. Existing unknown-holiday
tests now use still-unknown Sep 8. The golden artifact is unchanged; the current
policy comparison permits only version/hash and the exact additional 1,140
required/missing minutes for the previous-week profile plus removal of Sep 7's
unknown-calendar reason. All other readiness and decision/trade outcomes must
match.

Implementation commit: `3bf4ed74b31887eb0ba8a5a3a0688a5da6d1bf76`.
[CI run 35394334872](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35394334872)
passed all four jobs; exact summaries were verified from job logs:

| Platform | Python | Passed | Failed | Errored | Skipped |
| --- | --- | ---: | ---: | ---: | ---: |
| Windows | 3.11.9 | 328 | 0 | 0 | 0 |
| Windows | 3.12.10 | 328 | 0 | 0 | 0 |
| macOS | 3.11.9 | 328 | 0 | 0 | 0 |
| macOS | 3.12.10 | 328 | 0 | 0 | 0 |

The CI-record follow-up changes documentation only. No authenticated desktop or
provider behavior was tested. Pre-commit staged/history scanning checked 191
blobs with zero forbidden paths, secret-pattern candidates or tracked ignored
files. The private origin and implementation branch were verified before push.

## Concrete gaps addressed

The transport previously began an epoch when it sent a subscription request.
The closeout requires matching successful SignalR completion before publishing
the epoch or forwarding trade prints. Trades racing the completion are bounded
and retained in order; rejection, timeout or overflow uses existing disconnect
recovery. This is a data-ingress correction, not a strategy or order-rule change.
The pending buffer is capped at 1,000 prints and 1 MiB of encoded trade messages.
The acknowledgement deadline is 15 seconds from request; detection can wait for
the existing 15-second socket receive timeout. These limits cover the pending
trade queue, not all WebSocket framing memory. Buffered events retain trade
timestamps; application receipt timestamps still describe callback delivery,
which occurs after acknowledgement, not exact network arrival.
The shared transport also serves Practice, so its connection timing is affected;
the Practice runner and broker-order methods are unchanged and were not run.
See the [SignalR protocol](https://github.com/dotnet/aspnetcore/blob/main/src/SignalR/docs/specs/HubProtocol.md)
for invocation/completion correlation. Real provider validation is still required.

The CME interactive full calendar was inspected with Futures selected, the
product search `MNQ`, date 2026-09-07, and matching Sep 6/7/8 table headers.
The specific Micro E-mini Nasdaq-100 Index Futures row shows Sunday 17:00 CT
open, Monday 12:00 CT preopen (no matching), and Monday 17:00 CT reopen.
This supports exactly the analytical Sep 7 interval **Sunday 18:00 through
Monday 13:00 New York**, or **2026-09-06 22:00 through 2026-09-07 17:00 UTC**.
The exchange clearing trade date is Sep 8; it is not our analytical session label.
Only Sep 7 is certified by the new override, bound to the source and review date.
Sep 8 remains unknown, while Sep 6 retains the existing closed-weekend session
rule. Other holidays, expiry Fridays and years outside 2026 remain conservative.
Product-wide hours do not establish exact expiry times.

## Real recording and retained backup

Read-only inspection completed at **2026-09-18 20:47:48 UTC / 10:47:48 HST**.
The source is the database previously selected for provenance migration:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\data\shadow-independent.sqlite`

Preserved pre-migration backup:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\data\backups\shadow-independent-before-provenance-69971429eae14a0891ecac5021cb41be.sqlite`

| Table | Current source | Preserved backup |
| --- | ---: | ---: |
| prints | 735,026 | 735,026 |
| trades | 27 | 27 |
| state | 2 | 2 |
| events | 138 | 138 |
| decisions | 80 | 80 |
| print_provenance | 0 | Absent, as expected |

Both integrity checks pass, foreign-key checks return no errors, and all five
original tables have matching ordered-row hashes. Database and WAL file hashes
were unchanged across the inspection. SQLite may coordinate SHM read locks;
this is not a claim that shared-memory lock bytes were untouched.
No migration, record rewrite, deletion, quarantine, strategy evaluation or
provider call occurred. SQLite user_version remains 0 in source and backup.

The full bounded auditor scanned all 735,026 prints: all are legacy unknown,
zero valid provenance groups, zero dangling provenance rows and zero reported
structural anomalies. Its status is **unavailable**, correctly: this recording
cannot establish real contract/connection identity or reconnect continuity.
Chronology/sequence checks for identified groups cannot be applied to these
legacy rows; zero anomalies is not proof of their chronology or completeness.
Detailed evidence stays outside Git in
`.local-backups/m1-closeout-runtime-audit.json`.

## Remaining decisions and evidence before full sign-off

1. **Controlled real feed/reconnect validation.** Obtain a new data-only capture
   from the current application. Record the exact contract, distinct reconnect
   identities, historical recovery outcome and a valid offline parity result.
   A manual Stop/Connect pair alone does not exercise internal socket recovery.
   Existing legacy recordings cannot substitute for this evidence.
2. **Calendar coverage.** Obtain the remaining product-specific MNQ holiday and exact-contract
   expiry intervals, or explicitly accept the current unavailable-date limitation
   for a bounded M1 release. No waiver is implied by this document. Unknown
   periods stay unavailable; generic floor/settlement hours are not substitutes.
3. **Scope disposition.** Record explicit acceptance or follow-up ownership for
   provider-revision cache refresh and shared quota coordination from the design
   proposal. Existing bounds do not implement those policies. Diagnostic
   readiness remains non-gating by the approved compatibility constraint; adding
   strategy gates is a separate behavior change, not a closeout shortcut.

Public source review on 2026-09-18:
[ProjectX realtime documentation](https://gateway.docs.projectx.com/docs/realtime/)
lists the trade payload fields without a market-trade identifier or provider
sequence, and its example resubscribes after reconnection. That public schema
does not establish lossless delivery or account entitlement. The
[CME schedule page](https://www.cmegroup.com/trading-hours.html) distinguishes
Globex, floor and settlement schedules. Its interactive product table supplied
the narrow Labor Day evidence above; the static web extract did not. No policy
values for other holidays were inferred from this observation.

## Bounded live validation procedure

- Use a separately selected local test runtime with no recovered position or
  pending order; preserve original databases/backups. Keep paper entries disarmed
  and adaptive research disabled. Never launch the Practice runner.
- Enable the existing opt-in replay capture before Connect, following
  [REPLAY-BUNDLES.md](REPLAY-BUNDLES.md#using-the-tools). There is no dashboard
  capture toggle; use the existing authenticated local API through the supported
  procedure. Do not paste credentials or local access tokens into reports.
- Observe warm-start completion or its explicit failure, then collect a short
  stream. Keep below the existing 50,000-record/16-MiB capture limits. Stop if
  capture reports invalidity; an invalid capture cannot establish parity.
- Exercise an agreed controlled socket interruption in the isolated session;
  observe the gap, fresh epoch, disarmed historical recovery and fresh receipts.
  Do not disrupt another running trading application or shared network connection.
- Stop and wait for workers, export the replay bundle before another Connect,
  then replay offline and run `audit-recording` on the explicit new journal.
  Keep artifacts under ignored data/reports directories. Investigate mismatches;
  never regenerate expected outcomes to make acceptance pass.
- Record platform, code/config/calendar versions, exact paths, UTC observation
  interval, outcome and remaining uncertainty. No profitability or complete
  exchange-delivery conclusion follows from a short successful run.

## Repository boundary

Closeout branch: `codex/m1-closeout`, based on the verified private remote
checkpoint above. Changes are limited to acknowledgement handling, its tests,
the source-bound Labor Day calendar override/tests and documentation.
No strategy, risk, execution rules or database schema changed.
No runtime artifacts are committed. Existing branches and the baseline tag are
preserved; no merges or M2 work are included.

Exact changed files:

- `MNQ-Pilot/pilot/projectx.py`
- `MNQ-Pilot/calendar-coverage.json`
- `MNQ-Pilot/tests/test_reconnect.py`
- `MNQ-Pilot/tests/test_calendar_policy.py`
- `MNQ-Pilot/tests/test_readiness.py`
- `MNQ-Pilot/tests/test_acceptance_matrix.py`
- `MNQ-Pilot/tests/test_replay_bundle.py`
- `docs/M1-CLOSEOUT.md`
- `docs/M1-ACCEPTANCE.md`
- `docs/CALENDAR-POLICY.md`
- `docs/RECONNECT-RECOVERY.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

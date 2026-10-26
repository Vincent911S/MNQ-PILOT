# MNQ PILOT session handoff - Practice certification in progress

## Completed Core source audit - October 25, 2026, 16:12 HST

Standalone capture `orderflow-20261026T014159Z-c59a58df` completed its 30-minute
limit normally: 588,950 receipts, subscriptions acknowledged, no capture failure
and no cleanup failures. Independent source audit accepted 1 / excluded 0 /
invalid 0, with no blockers. Receipt SHA256:
`044c834ff43fd0167bcdae50354445b055af4fa48f1ced2d55c22e89445a4628`.
Audit retained locally at reports/core-capture-audit-20261026.json.
The source contains 53,737 trades in futures session 2026-10-26. This is an
audited capture, not a newly eligible labeled research session: the last verified
research campaign remains 5/15 until labeling/campaign evidence is evaluated.
Previous failed recording and censored shadow evidence are untouched.

Core momentum code: 4510ff4; read-only desk: 5ca05cb, on
codex/tradingagents-supervisor, pushed privately without merge. Final full Windows
suite: 1,258 passed / 0 failed / 0 errored / 25 skipped. Native Core: 10 passed;
native combined regression: 96 passed. Desk checked in browser and HTTP mutation
rejection verified. macOS untested. No broker orders or risk-limit changes.

Next external step: user starts Collect-Continuous-Research.cmd with credentials
locally. Then attach one fresh Core momentum shadow to that exact new source;
preserve same-session guards and all limits. No automatic retries after faults.
Core is NOT fully accepted: real forward lifecycle, further recovery acceptance,
and separately armed supervised Practice certification remain outstanding.


## Core momentum implementation - October 25, 2026

User approved a simpler momentum baseline for Core validation. See
[CORE-MOMENTUM.md](CORE-MOMENTUM.md) for frozen rules, commands and limitations.
One deterministic rule now runs through the shared native account without
Kronos/Qwen dependencies. Existing risk limits and broker behavior are unchanged.
Offline preserved-data replay completed one uncensored round trip; it is not
forward acceptance or proof of edge. A standalone read-only Core desk is now available via Open-Core-Desk.cmd
at http://127.0.0.1:18773/. Fresh forward lifecycle, broker operations integration
and separate locally armed Practice certification remain pending.
The current standalone capture is allowed to finish; no restart or orders.


## Core-first scope approved - October 25, 2026

The user approved pausing feature expansion to complete MNQ PILOT Core.
Follow [Core scope and acceptance checklist](MNQ-PILOT-CORE.md). Preserve existing
research/evidence and let active market-only collection finish. No broker arming,
old-account reset, deletion or automatic fault recovery is authorized. Combined
learned strategy acceptance remains separate from the simpler Core baseline.

## Collector reliability hardening - October 25, 2026

See [review and simplification assessment](CAPTURE-RELIABILITY-REVIEW.md).
Capture `orderflow-20261026T011451Z-6a61cbab` stopped after 115 seconds with
FeedError; its 50,807 receipts and original hash remain preserved. The precise
cause cannot be recovered from the generic report. Eligibility remains 5/15.

Collector fixes add safe stage/reason diagnostics, independently retained cleanup
failures, incomplete-message rejection and legacy byte/free-space guards.
Full Windows suite: 1,247 passed / 0 failed / 0 errored / 24 skipped.
Native combined suite: 96 passed / 0 failed / 0 errored / 0 skipped.
macOS and a fresh real-provider capture remain unverified.

Next: one standalone 30-minute market-only capture with local credentials, then
inspect final diagnostics and audit evidence. Do not run competing collectors.
The full-composite shadow lifecycle remains a separate gate before Practice.
Prior open/censored simulation evidence, risk limits and trading remain unchanged.
Simplification is recommended in the report, not silently implemented as a change
to the approved model/strategy protocol. No automatic restart or orders enabled.

## Shadow ValueError repaired - October 20, 2026, 22:06 HST

Supersedes the historical running status below. Retry
`combined-20261021T052251Z-f2170f33` stopped at 05:32:36 UTC October 21.
Kronos had one BUY fill, 5 MNQ at 29890.50, with two protective orders and one
open/censored simulated position at stop. Last marked trade net was -$46.10,
not realized/current P&L. Flow and full-composite variants had zero attempts.
Original risk deadline 07:23:27 UTC has expired. No restart, reset or broker orders.

Confirmed root cause: two valid distinct-price quotes at receipt offsets
94,033,493 and 94,041,357 shared availability 05:32:33.895306 UTC, while provider
times advanced from 05:32:33.620 to .748. The native adapter raised
`Distinct-price quote availability tie requires separate validation`.
The repair preserves receipt order and exact clocks, flushing equal-time
successors separately; existing insertion latency prevents immediate entry fills.
Regression, malformed data, stale-source and all account/risk guards remain.
Failure reporting now retains safe stage/type/module/line/batch metadata.

Validation: full Windows suite **1,238 passed / 0 failed / 0 errored / 24 skipped**
(1,262 total). Explicit native combined suite **96 passed / 0 failed / 0 errored /
0 skipped**. Tests cover same-time entry latency, both stop/target orderings,
single exit, split-batch parity and safe diagnostics. macOS not tested here.
The actual offending 82-quote window passes a separate no-decision diagnostic
replay. This is not a trade lifecycle or Practice acceptance result.

Preserved evidence: `reports/quote-valueerror-evidence-20261021.json` and
`reports/quote-tie-recorded-window-result.json`. Original stopped snapshot SHA256
remains `04f6d98a991ddc8925af3329fb3d8e187b4ae0cf06659828a89855184b9a3102`.
Existing capture `orderflow-20261021T051749Z-a8369b56` continues unchanged;
published bytes exceeded 1.04 GB during verification. No source data/backups
deleted or rewritten. Existing strategy, sizing, loss limits and broker behavior
are unchanged; this changes shadow quote processing only.

Next: preserve/finalize the recording when appropriate, inspect the retained
trade via a separately labeled offline replay, and obtain explicit authorization
for a new bounded live shadow experiment. Do not silently restart this traded,
expired account. Require a nonempty, flat, uncensored full-composite lifecycle
and matching-code replay before Practice activation. The earlier source-integrity
failure remains unexplained; this fix addresses the proven ValueError only.

## Single approved observer retry running - October 20, 2026, 19:24 HST

User explicitly approved one observer-only retry after the preceding integrity
stop. Verified the collector was still running, no observer remained, and the
failed run had created no native accounts/orders/fills. Started PID 27232 on
unchanged repaired code `0a242dc`, new experiment
`combined-20261021T052251Z-f2170f33`, attached to the same capture
`orderflow-20261021T051749Z-a8369b56` and connection identity. No collector restart,
old-run changes, broker orders or additional retry authorization.

At 05:23:56 UTC the feed was fresh, all six Qwen roles had completed cycle
`team-20261021T052304Z-0c74ef06`, and all three native variants were running,
flat and uncensored with zero attempts, orders, fills, losses and P&L. Shared
window anchor **05:23:27.038740 UTC October 21 / 19:23:27 HST October 20**;
entry deadline **21:23:27 HST October 20**. Existing sizing/loss/attempt limits
are unchanged. This confirms startup/first review only, not completed lifecycle
acceptance. The original integrity failure remains unexplained and preserved.

Logs: `reports/quote-gap-retry-20261021-{out,error}.log`. Collector and observer
are left running for the bounded experiment. Next inspect actual candidates,
fills/exits and censoring; require finalized capture/replay before Practice
acceptance. No automatic restart or entry-window extension if this retry stops.

## Live check blocked before accounts started - October 20, 2026, 19:21 HST

User authenticated continuous capture `orderflow-20261021T051749Z-a8369b56`.
MNQZ6 recording growth, earlier-session history and startup bridge are present.
Started observer PID 30836 on repaired code `0a242dc`, creating
`combined-20261021T051825Z-a92af4e4`. It stopped at 05:18:33 UTC with
`SOURCE_INTEGRITY_INVALID`, before native account creation (results empty,
decision hashes empty, no simulated orders or fills). Kronos completed inference;
Qwen cycle `team-20261021T051832Z-0767d3a3` cancelled after the observer stopped.
All proposed variants were rejected as QWEN_CYCLE_INCOMPLETE. Preserve this failure.

This is not the stale-side timing failure. The current reader does not retain
the precise underlying integrity exception, so its cause remains unconfirmed.
An independent read-only reader then completed 100 incremental polls without an
integrity error, processing 18,089,362 published bytes with status live. No
evidence has established corrupted receipts; an intermittent read/publication
failure remains only a hypothesis. Collector continues unchanged. Logs:
`reports/quote-gap-live-20261021-{out,error}.log`; immutable live-final evidence
is under the combined run. No broker orders or permission changes.

Requested approval for one controlled observer-only retry on the same recording,
because automatic restart after integrity faults is not authorized. Do not claim
the live lifecycle is verified or the observer still running. Pending user reply;
continue preserving the capture. No source code changed in this verification.

## Shared shadow timing repair - October 20, 2026 HST

User approved the timing fix and fresh full shadow lifecycle verification, with
unchanged risk limits and preserved prior data. Astra Medium confirmed. Shared
`shadow-quote-gap-v1` now records stale-side quotes as price-free gap markers in
both live shadow and finalized replay. Flat variants recover on fresh prices;
gap-era decisions are discarded. Outstanding entries/positions/unsettled owners
remain censored, may be followed to provisional exit on later valid quotes, and
cannot resume entries or qualify as accepted evidence. No stale fill is invented.
Ten-second source loss and malformed/identity/session faults remain terminal.
See [continuous research](CONTINUOUS-RESEARCH.md) for exact semantics.

Windows full suite: **1,237 passed / 0 failed / 0 errored / 22 skipped**,
1,259 total. The nine added native cases account for the increased default skips.
Explicit optional native combined suite: **93 passed**, zero failures/errors/skips.
Tests demonstrate all-three-variant synthetic round trips after flat recovery,
streaming/replay fill parity, censoring during pending/open exposure, unchanged
deadlines and no same-time-price guard bypass. Logs `quote-gap-full.log` and
`quote-gap-native-final.log`; earlier failed test log retained. macOS untested.

Kronos assets/native Nautilus and dedicated local Qwen preflight passed. Real
full-composite lifecycle acceptance remains PENDING: no new market recording or
trade is claimed by these synthetic tests. The previous October 14 runs remain
unchanged, including unresolved/censored positions. A new matching-code source
and forward model decisions are required. No broker login/order/arming performed.
Existing 120-minute window, 5-10 MNQ, $250 planned risk, $1,000 daily loss,
three attempts/two losses and all other limits remain. Research cohort stays 5/15.

## Combined Practice preparation - October 20, 2026 HST

User confirmed Astra Medium and authorized offline improvements toward Practice.
Branch `codex/tradingagents-supervisor`, based on `aa69308`. Reproduced the
October 14 shadow stop: ask event age 2.192641 seconds exceeded the unchanged
two-second limit; the next fresh quote arrived 0.401 seconds later. Kronos and
Kronos/flow retained open simulated positions and censored outcomes. Full composite
had zero attempts. Historical "running" entries below are point-in-time records,
not current runtime status. No prior run was restarted, repaired or overwritten.

Added bounded timing-fault evidence to live/final simulation status and the
offline `Check-Combined-Readiness.cmd` / `pilot.combined_readiness` check. It
reuses actual replay acceptance validation and never logs in or arms an account.
Current result: blocked by unresolved/censored outcomes and missing accepted
nonempty full-composite replay. Report retained at
`MNQ-Pilot/reports/practice-readiness-20261020.json`.

Windows full suite: **1,237 passed / 0 failed / 0 errored / 13 skipped**,
1,250 total. Explicit native combined suite: **84 passed**, no failures/errors/
skips. Initial failed logs preserved; final logs `practice-readiness-full-final.log`
and `practice-readiness-native-final.log` under ignored reports. macOS untested.
No strategy, sizing, loss limits, timing thresholds, broker orders or arming
permissions changed. Research remains **5/15 sessions, 10 remaining**.

Next: review degraded-quote handling without hiding entry/exit uncertainty,
then obtain fresh matching-code full-composite shadow evidence, account preview
and exact local Practice approval. New code requires a fresh frozen experiment;
do not update old manifest hashes. See [Practice readiness](PRACTICE-READINESS.md)
for investigation, operation and the remaining gates.

## Research capture verified - October 20, 2026 HST

Completed capture `orderflow-20261020T235005Z-93091bcc` spans 13:50:08 to
14:20:07 HST (23:50:08 UTC October 20 to 00:20:07 UTC October 21). It closed
normally at the 30-minute duration limit with subscriptions acknowledged and
broker orders disabled. The recording contains **462,567 receipts**: 46,366
trades, 22,369 quotes and 393,832 depth records for `CON.F.US.MNQ.Z26`.
Receipt count/hash, identity/availability checks and volume conservation passed;
56,276 contracts of observed trade volume were conserved. Receipt SHA-256:
`8d06615af5ffd8383997f9e6c50dda1ae998960d38bf0f316bc02d2bb0c0f1f6`.

Offline cumulative campaign `campaign-20261021T002157Z-713b5880` accepted all
five explicit sources (zero invalid/excluded) and verified **5 / 15 eligible
distinct labeled futures sessions; 10 remain**. Dates: October 8, 9, 12, 13
and 21, 2026. This local October 20 afternoon capture belongs to the October 21
futures trading session. The dataset contains **144 observations**, including
27 from this capture. Its excluded label opportunities remain recorded: two
entry-latency, one label-latency and one end-of-capture censoring event. No
receipt was deleted or rewritten to obtain eligibility.

Evidence is retained locally under `MNQ-Pilot/reports/orderflow/` and
`MNQ-Pilot/reports/confluence-pipeline/campaign-20261021T002157Z-713b5880/`;
the research report is under the matching `reports/confluence/` campaign.
`pipeline_status` verified the sealed result/report hashes. Status remains
`insufficient_data`: no model selected, trials run or holdout consumed.
These are bounded exploratory captures, not full-session coverage or completed
forward validation. Observed depth was ready at audit end; synchronized depth
and exchange continuity remain unverified.

All prior recordings, failures and campaign results are preserved. This audit
does not restart or validate the historical shadow experiment described below.
No strategy, sizing, risk, trading or application code changed; no broker orders
were enabled. No unit suite rerun for this evidence/documentation-only update.
Next: collect ten additional distinct eligible sessions under the existing
criteria, then perform the gated research evaluation.

## New shadow window live-verified - October 14, 2026, 00:15 HST

User authenticated capture `orderflow-20261014T101325Z-329caff0`; recording growth
and earlier-session context verified. Startup bridge available at 10:14:02.452820
UTC. Existing waiting observer attached without reconnecting the feed. First full
Qwen cycle `team-20261014T101407Z-f0bb9c08` completed all six roles, and combined
experiment `combined-20261014T100522Z-4e3abdc9` recorded decisions at 10:14:37 UTC.
All three variants rejected the initial forecast as below the cost threshold.

Native accounts are running, uncensored and flat with zero attempts/losses/P&L.
Verified new risk-window anchor **10:14:37.514648 UTC**, or **00:14:37 HST**;
two-hour entry deadline **02:14:37 HST October 14**. Existing sizing, loss,
attempt, protection, source-fault and session rules remain. No broker orders.
Original recordings/failures are preserved. This confirms startup and first
review, not a completed trade lifecycle or certified unattended operation.
No code changes or new tests in this verification; implementation `3200d83`.

## Explicit new shadow window - October 14, 2026, 00:06 HST

User approves one new shadow entry window tonight with existing sizing/loss limits,
prior data preserved and no broker orders. Prior same-session variants were all
zero attempts, fills, orders, positions, losses and net P&L. The preceding recovery
experiment `combined-20261014T083604Z-ffd68508` stopped at 09:52:50 UTC with
QUOTE_SIDE_TIMING_INVALID and censored flags; that outcome remains unchanged.
This is a newly authorized experiment, not a relabeling of the faulted account.

Live simulations now receive an explicit observation-start boundary retained in
their plan. Pre-boundary receipts still warm features but cannot become new live
quotes or historical stale-side faults. Fresh quotes retain every timing check.
Inherited windows still retain their deadline when the continuation flag is used.
No strategy thresholds, sizing, loss limits, broker behavior or historical receipt
timestamps were changed. Regression tests cover exclusion and post-boundary faults.

Windows full suite **1,226 passed / 0 failed / 0 errored / 13 skipped**, 1,239 total.
Explicit native suite **73 passed / 0 failed / 0 errored / 0 skipped**; logs
`reports/new-shadow-window-{full,native}.log`. macOS untested. Changed code:
`combined_live_sim.py`, `combined_shadow.py`, `research_live.py`,
`tests/test_combined_continuous.py`; AGENTS/continuous/handoff docs updated.

New observer PID 25452, experiment `combined-20261014T100522Z-4e3abdc9`, boundary
10:05:22.181931 UTC. No continuation supplied, per explicit new-window approval.
It is WAITING_FOR_FRESH_DATA, not yet taking simulated entries. The two-hour
account window starts at its first reviewed quote. Limits remain 5-10 MNQ,
$250 planned risk, $1,000 daily loss, three attempts, two losses, $1,500 objective,
$200 reserve, 10-minute hold and 15-second entry expiry. No broker authority.

Collector `orderflow-20261014T083506Z-1b839e5e` last wrote at 10:02:12 UTC and
its process is gone without FINAL; preserve it. Cause of this latest exit is
unconfirmed (asked user). Reopened continuous market-only launcher for local login;
no replacement capture exists yet. Logs `reports/new-window-observer-{out,error}.log`.
Next: inspect fresh recording, startup bridge, completed Qwen/Kronos cycles and
native account anchor after user authentication. Do not claim live entries active
until verified; do not automatically reset another window or restart after faults.

## Operator closure confirmed; recovery launched - October 13, 2026, 22:36 HST

User confirmed they closed the previous collector console when leaving. This
explains the abrupt process termination and subsequent SOURCE_STALE stop; no
provider disconnection defect is established. Keep the original unsealed capture
and its unpublished tail untouched. For future clean stops use Ctrl+C and wait
for the final capture report before closing the window.

User authenticated a new continuous market-only capture:
`orderflow-20261014T083506Z-1b839e5e`, MNQZ6, earlier-session context available.
Fresh recording growth verified. Started observer PID 39928 using the explicit
empty stale-source recovery flag and predecessor `combined-20261014T012543Z-d613cbef`.
New experiment `combined-20261014T083604Z-ffd68508` hashes predecessor evidence
and retains window anchor 01:26:19.768569 UTC (already expired). No extra entry
time/attempts, simulated account losses or broker permissions were granted.
Automatic reviews report fresh source/reviewing. Logs:
`reports/stale-recovery-observer-{out,error}.log`. Collector and observer use
implementation `b0702ae`; this follow-up changes documentation only.

## Stale-source investigation and bounded recovery - October 13, 2026, 22:22 HST

Branch `codex/tradingagents-supervisor`, follows `655e8a5`. Collector
`orderflow-20261014T012407Z-4c30073d` stopped writing at 01:54:11 UTC and its
process is gone. No FINAL was written. All four published chunk-prefix hashes
verify; 264,678,378 published bytes plus an unsealed physical tail are preserved.
The configured 24-hour/20-million/8-GiB limits were not reached. No matching
Windows application crash/resource/reboot metadata was found. Abrupt process or
console termination remains a hypothesis, not a proven provider/socket bug.
Asked the user whether the console closed or showed an error. No fabricated seal,
tail trimming, reconnect or original-recording edits were performed.

Shadow `combined-20261014T012543Z-d613cbef` correctly stopped SOURCE_STALE ten
seconds after quotes ceased. All variants are uncensored, zero attempts/fills/
orders/positions/losses/P&L. User explicitly approves restoration with unchanged
risk. New opt-in `--recover-empty-stale-source` permits only this stop category
through the existing empty-account checks. It retains the predecessor hashes and
reason and inherits conservative window anchor **01:26:19.768569 UTC**. Other
faults/traded/censored accounts still reject. No missing prices are reconstructed.
The two-hour deadline is already expired at this later investigation; restarting
does NOT grant new entry time. Broker orders remain disabled.

Windows full suite **1,225 passed / 0 failed / 0 errored / 13 skipped**, total
1,238. Explicit native suite **72 passed / 0 failed / 0 errored / 0 skipped**.
Logs `reports/stale-recovery-full.log`, `stale-recovery-native-enabled.log`.
An initial optional run omitted the smoke flag and skipped 11; the explicit run
above covered them. macOS untested. Files: `combined_continuation.py`,
`research_live.py`, `test_combined_continuation.py`, AGENTS and continuous/handoff docs.

Continuous collector launcher opened for local credential entry at 22:21 HST;
no new capture existed at last inspection. Await actual collection, then start
the observer with the explicit predecessor/flag and inspect fresh reviews and
inherited deadline. Live recovery is pending, not claimed complete. The external
termination cause is unresolved; do not claim an application feed bug was fixed.

## Manager prompt-size repair - October 13, 2026, 15:59 HST

Branch `codex/tradingagents-supervisor`, follows `c04ec83`. User approved bounding
the manager input or evaluating a larger context. Retained failed cycle
`team-20261014T013705Z-ba57e7db` proves `PROMPT_BYTE_BOUND`: 14,041 UTF-8 bytes
against a 14,000-byte application cap, before the manager call. Five analysts
completed; the manager did not. This is not evidence of model context exhaustion.

Live prompt-only candle/feature tables remove repeated field names losslessly.
Original packets, full reports, timestamps, values, readiness and source hashes
are preserved. Exact prompts now have retained byte counts and SHA-256 digests,
including over-bound failures. Guard/output/context/daily budgets are unchanged;
no new model was downloaded. Existing Qwen 3.5 9B successfully processed the same
historical packet at 12,566 bytes with valid schema. Diagnostic is retained at
`reports/prompt-bound-model-diagnostic.json`, explicitly not forward evidence.

Files changed: `pilot/research_live.py`, `pilot/research_team.py`,
`tests/test_research_live.py`, this handoff and `docs/LIVE-ADVISORY-TEAM.md`.
Windows full suite: **1,224 passed / 0 failed / 0 errored / 13 skipped** (1,237
total); focused live suite 24 passed. Logs `reports/prompt-bound-{full,focused}.log`.
Initial sandbox-only tests encountered Windows temp access errors; final suite
used normal host permissions, without suppressing cleanup failures. macOS untested.
No strategy/risk/order rules, databases, model weights or recordings were changed.

Separate runtime blocker: the source stopped advancing around 15:54 HST and
`combined-20261014T012543Z-d613cbef` stopped at 01:54:21 UTC with `SOURCE_STALE`.
Automatic owner was already absent before code edits; the attempted graceful stop
therefore found no owner. All three variants retained zero attempts/P&L/positions.
No observer/collector restart, risk reset, account arming or broker order occurred.
Capture remains unsealed; preserve it. Prompt repair is tested, but live recovery
is NOT established. Investigate source termination before a controlled resumption;
the faulted run cannot use the existing OBSERVER_STOPPED-only empty continuation.
Do not erase failure state or manufacture a fresh within-session account budget.


## Shadow stop investigated; next-session restart - October 13, 2026, 15:26 HST

Implementation remains `bad7b01`, branch `codex/tradingagents-supervisor`.
User requested investigation and restart while keeping the collector and risk limits.
No application code or thresholds changed in this investigation.

Prior shadow `combined-20261013T193612Z-b1df69bb` stopped at 20:16:03 UTC
(10:16 HST) with `QUOTE_SIDE_TIMING_INVALID`. Retained quote at
20:16:00.792411 had ask event time 20:15:58.660000: age **2.132411 seconds**,
beyond the existing 2-second side-age limit. The bid side was newer. Next fresh
two-sided quote arrived at 20:16:00.947454, 0.155043 seconds later. No timestamps
were rewritten. This is the current conservative stop policy, not a startup
history regression or demonstrated broker defect. Exact cause of delivery/update
latency is unproven. Separately, a 2.046523-second quote interval at
20:12:46.187262 -> 20:12:48.233785 had already censored the native simulations.
All three variants had zero attempts, fills, losses, P&L, open orders and positions.
Do not erase censoring or continue this faulted account via the empty-run override.

Collector independently disconnected later at 21:20:12 UTC with
`WebSocketConnectionClosedException`; 715,118 receipts remain, unsealed.
No repair/sealing/eligibility assertion was made for that source. Original data,
model cycles, final states and failed evidence are preserved.

User started new capture `orderflow-20261014T012407Z-4c30073d`, MNQZ6,
connection `9f2aa8fa1d5d4b65b749583c8895ac3d`. Its completed startup bridge is
available on attempt 1. Confirmed futures trading day is **2026-10-14**, versus
2026-10-13 for the stopped experiment. A separate normal new-session observer was
started (no within-session risk reset or cross-gap position reconstruction):
`combined-20261014T012543Z-d613cbef`, process 7540; logs
`reports/session-shadow-20261014T012540Z-{out,error}.log`. Collector left untouched.
Existing two-hour window, count/loss/monetary/freshness rules remain; broker orders
disabled. This strict implementation can stop again on another stale-side event;
automatic pause/recovery is not implemented or claimed here.

Verification is read-only receipt tracing, session/flat-state checks and live
startup observation. No new tests run because application code is unchanged;
prior verified suite is 1,222 passed / 0 failed / 0 errored / 13 skipped, optional
native 71 passed. No macOS claim. No campaign rerun or eligible-session increment.

Live follow-up: first Kronos/Qwen review completed at 01:26:19 UTC. All variants
rejected for `FORECAST_BELOW_COST_THRESHOLD`; native status is running with fresh
source prefixes, zero fills and unchanged limits. No observer error logged.


## Approved controlled restart verified - October 13, 2026, 09:38 HST

Branch `codex/tradingagents-supervisor`; follows `9250b4d`. User explicitly approved
the controlled collector restart. Prior capture `orderflow-20261013T191622Z-add3ab81`
sealed on operator Ctrl+C at 19:31:19 UTC: **174,159 receipts**, acknowledged
subscriptions, matching retained final hash, `receipts_sealed: true`. No force kill,
deletion or overwrite. Prior shadow `combined-20261013T191557Z-908457d5` was stopped
flat with zero attempts, losses, orders and P&L for all three variants.

New market-only capture: `orderflow-20261013T193137Z-3a59850d`, MNQZ6, connection
`32d3fc7366d044f0843753797dcd8806`. It downloaded 1,291 earlier-session candles.
Bridge v2 successfully recovered the complete 19:31 UTC startup minute on its
first request, available **19:32:02.531040 UTC**. The new live run therefore
verifies a usable repaired seam; delayed retries themselves are covered by tests,
not demonstrated by this first-attempt success. Original failed bridge preserved.

Observer PID 15108, logs `reports/startup-restart-observer-{out,error}.log`.
Experiment `combined-20261013T193612Z-b1df69bb` resumed actual Kronos, Qwen and
native simulation. Kronos completed four paths at 19:36:34 UTC; the first combined
decision at 19:37:00 UTC rejected all variants for `FORECAST_BELOW_COST_THRESHOLD`,
not a context gap. No forced entry; no broker orders. All variants were flat,
uncensored and updating when inspected. Real nonempty composite lifecycle and
separate Practice acceptance remain pending.

To honor unchanged budgets during this explicit restart, added a narrow
`--continue-empty-shadow <prior-run>` option. It accepts only compatible same-session,
uncensored stopped zero-entry accounts with retained hash-bound decisions; it rejects
traded/open/uncertain accounts. All variants inherit the original conservative clock
**19:17:32.114616 UTC** (deadline 21:17:32 UTC), not a fresh two hours. Native offline
replay also uses that anchor. This is not general position recovery. Do not restart
again automatically or use it to erase activity. Existing monetary/count limits,
strategy thresholds, broker behavior and arming gates are unchanged.

Files: `pilot/combined_continuation.py`, `combined_native.py`, `combined_replay.py`,
`combined_shadow.py`, `research_live.py`, `tests/test_combined_continuation.py`,
`tests/test_combined_continuous.py`, and continuous-research/handoff documentation.
Final Windows: **1,222 passed / 0 failed / 0 errored / 13 skipped**, 1,235 total.
Optional native combined: **71 passed / 0 failed / 0 errored / 0 skipped**. Logs
`reports/startup-restart-{full,native}.log`. UI unchanged; prior 82 JS passes apply.
macOS untested. No runtime evidence staged. Leave collector and observer running;
next action is inspect fresh cycles and any valid forward SIM entry/exit evidence.

Follow-up at 09:38 HST: a second Kronos four-path forecast completed at 19:37:34
UTC. It produced a Kronos-only candidate; native SIM rejected it because price
had moved from the frozen forecast reference. Flow/composite variants rejected
for `FLOW_DEPTH_DISAGREEMENT`. These are policy filters, not startup gaps; no
thresholds were relaxed. Dashboard visibly shows completed forecasts and updating
SIM variants. Old capture's full logical receipt SHA was independently recomputed
and matches FINAL. The new collector and observer remain running.


## Startup history repair v2 - October 13, 2026, 09:31 HST

Branch `codex/tradingagents-supervisor`; follows `9211ba0`. The user authorized
fixing the missing startup candle while keeping collection and existing risk
limits. Root failure is confirmed: one completed-history request at close +2s
returned no usable bar, with no publication retry. Provider publication lag is
the leading hypothesis, not yet demonstrated by a successful later response.

`pilot/research_history_bridge.py` now makes at most four fixed-interval requests
at close +2/+10/+30/+60s. Only empty/valid incomplete results retry. Every attempt
retains its own CSV/metadata and digest, followed by a new canonical successful
sidecar only when all expected completed minutes validate. Consumers verify
attempt hashes and actual final availability; v1 evidence remains compatible.
No repair is backdated into prior Qwen/Kronos decisions. No risk/strategy/broker
code changed. Tests added in `tests/test_combined_shadow.py`; related architecture,
roadmap, continuous research instructions and AGENTS updated.

Final Windows suite: **1,219 passed / 0 failed / 0 errored / 12 skipped** (1,231
total). Optional actual-native combined suite: **67 passed / 0 failed / 0 errored /
0 skipped**. Logs: `reports/startup-bridge-v2-full.log` and `startup-bridge-v2-native.log`.
An earlier incorrectly named module invocation failed import discovery; the final
discovery run above passed. UI source unchanged; prior 82 JS passes apply.
macOS untested. Runtime evidence remains ignored; no database/schema changes.

**Runtime/activation boundary:** collector `orderflow-20261013T191622Z-add3ab81`
was left running uninterrupted and has rotated successfully to a second chunk.
Its original failed bridge remains unchanged; this already-loaded process cannot
run v2 without restarting. Do not inject code, extract its token, or start another
authenticated connection that could disconnect it. Observer was gracefully stopped
at 19:24:53 UTC before edits; `combined-20261013T191557Z-908457d5` has a retained
stopped outcome with zero fills/attempts on all variants. Its original entry-window
clock and evidence remain. No automatic new SIM account/reset/restart occurred.

Next: obtain user agreement to a controlled collector transition (or allow the
current recording to finish), then locally authenticate the repaired launch and
verify actual bridge recovery and resumed forecasting. Preserve source/run
separation, prior account evidence and existing risk windows; do not silently give
a replacement simulation a fresh budget to manufacture trades. Until then this
is an offline-verified fix, **not a repaired live run or completed shadow acceptance**.


## Continuous collection and persistent native shadow - October 13, 2026, 09:22 HST

Branch `codex/tradingagents-supervisor`; follows published `4f6174e`. User approved
continuous market-only recording and shadow simulation to observe trade exits.
See `CONTINUOUS-RESEARCH.md` for implementation, changed files and operating limits.
This supersedes the older continuous-recording follow-up below only for this scope.
No strategy/risk thresholds, broker orders, Practice activation or runtime database
migration. Original recordings, failed calls and censored positions are preserved.

New launchers: `Collect-Continuous-Research.cmd` and `Start-Continuous-Shadow.cmd`.
One connection rotates complete receipt batches at 64 MiB/30 minutes without
resetting simulated accounts or positions. Collection stops at the session boundary,
24 hours, event/storage caps, operator stop or genuine source faults; no automatic
reconnect. Existing two-hour SIM entry window, attempt/loss caps and risk rules stay.
Native engines process future quotes while serial Kronos/Qwen reviews run separately.
Live snapshots cannot authorize Practice; finalized independent replay still applies.

Verified Windows core: **1,213 passed / 0 failed / 0 errored / 12 skipped**,
1,225 total. Optional combined environment: **61 passed / 0 failed / 0 errored /
0 skipped**, including actual Nautilus streaming entry/exit and parity tests.
JavaScript: **82 passed / 0 failed / 0 skipped**. Counts overlap across Python
environments. Logs: `reports/continuous-{full,native,js}-final.log`. Independent
scoped integrity review found no outstanding implementation blocker. macOS remains
untested; GitHub Actions manual-only. Runtime files remain Git-ignored.

Live capture `orderflow-20261013T191622Z-add3ab81` is running after local user
authentication. It loaded 1,276 completed earlier-session candles, zero missing
minutes in that downloaded range. Live trades/quotes/depth are recorded; depth is
empirically ready. Experiment `combined-20261013T191557Z-908457d5` has persistent
native SIM engines and actual Qwen reviews. Viewer http://127.0.0.1:18772/ visibly
shows live pressure, agent reports and updating per-variant flat positions.
No simulated fills had occurred at this check. Live rotation and a full-composite
round trip are not yet established by provider evidence.

**Observed provider-history limitation:** the single approved completed-startup
fetch for 19:16 UTC returned `EmptyDatasetError` at 19:17:02 UTC. Its unavailable
sidecar and empty CSV remain intact. The initial Kronos forecast succeeded using
the preceding completed history; subsequent cycles correctly block with
`CONTEXT_GAP` (decision summary says `FORECAST_SOURCE_MISMATCH`). Do not mistake
this for successful continuous forecasting. Qwen and recording continue. A full
128-minute contiguous live tail would be needed to age out the gap, beyond this
experiment's existing entry window; do not reset its risk clock to obtain trades.
Next targeted work is a retained, bounded provider-publication-delay repair,
without overwriting failed history evidence or changing chronological availability.
Do not silently add retries to the currently approved single-fetch path.

Runtime at checkpoint: viewer PID 17112, observer PID 1776; collector launched via
interactive CMD PID 12172. Hidden logs use `continuous-*-20261013T191555Z-*.log`.
Leave market collection running. Recheck process/evidence freshness on resume;
PIDs are observations, not durable identity. Do not modify frozen source code under
the running experiment. No old position is stitched across the overnight data gap.


## Combined capture finalized and native replay verified - October 12, 2026, 18:15 HST

Branch `codex/tradingagents-supervisor`; implementation checkpoint `ed4d239`.
This entry supersedes the capture-in-progress status below. The market-only
capture `orderflow-20261013T033427Z-4d680f1e` ended normally at its duration limit,
04:04:30 UTC, with 329,422 receipts. Original receipts/history/bridge and failed
experiments are retained. No broker orders were enabled or sent.

All 18 cycles in `combined-20261013T034608Z-4d5db9c7` completed real Kronos and
six-role Qwen review. Final native replay is
`replay-1d6411f6d6874ab1bbadfe6d4423a1b7` inside that ignored run directory.
Kronos alone had one simulated six-MNQ short entry at 03:59:11 UTC, still open
when recording ended about five minutes later; this is censored, with no complete
trade P&L. Kronos/flow had no fills. The full Kronos/flow/Qwen composite had zero
candidates and fills: 5 below-cost forecasts, 10 flow/depth disagreements,
1 Qwen-direction mismatch and 2 forecast-path disagreements.

The replay initially rejected two identical-price quotes sharing one local
availability timestamp. Their clocks/order are now preserved. Actual regressions
and distinct-price ties still reject. Native tests prove equal-time events cannot
fill a just-submitted entry. Offline evaluator revisions are separately hashed;
all forward model/feature/decision/risk code remains frozen to the original plan.
Activation binds the exact evaluator revision and original decision set.

Verification: Windows 1,197 total, **1,190 passed / 0 failed / 0 errored / 7 skipped**
(optional native tests); optional combined suite **52 passed**, zero failures,
errors or skips. Prior unchanged JavaScript suite 81 passed, existing optional
Nautilus suite 9 passed. macOS untested; Actions manual-only. An independent
integrity review found no outstanding blocker in the scoped evaluator repair.

**Practice acceptance remains blocked:** the real full-composite sample is empty.
The approval validator explicitly rejects it. Do not relax thresholds, manufacture
fills, reset limits or arm an account. Next is a fresh market-only combined shadow
run under current code to collect a qualifying complete lifecycle, then separate
read-only account preview and exact local consent. Research session/holdout gates
remain separate; no new eligible-session count was asserted.

The research observer was stopped gracefully after capture; its owner file is
absent. The viewer remains at http://127.0.0.1:18772/ and visibly shows retained
decisions, completed Nautilus simulation and disabled execution. Start a new
observer with `Start-Combined-Shadow.cmd` before the next locally authenticated
capture. No collector, Practice runner or order submission was auto-restarted.
See `COMBINED-SHADOW-IMPLEMENTATION.md` for exact evidence and follow-up files.

## Combined learned Practice buildout - October 12, 2026, 17:49 HST

Branch: `codex/tradingagents-supervisor`, implementation follows `b0b284a`.
The user approved full isolated Practice buildout with Kronos/Qwen inputs routed
to deterministic decision/risk/execution agents. Implementation is complete and
disarmed. Do not confuse this with completed shadow acceptance or account arming.

Read `COMBINED-SHADOW.md` and `COMBINED-SHADOW-IMPLEMENTATION.md` for exact scope,
files, evidence and operating steps. New local launchers provide shadow startup,
disarmed manifest preparation, five-minute read-only preview and separately
gated execution. Existing candidate/overnight permissions cannot arm this policy.
No new Practice run, broker order, risk-limit change or funded/live activation.

Final Windows core tests: **1,188 passed / 0 failed / 0 errored / 5 skipped**
(1,193 total). Optional combined tests: **48 passed**, including actual Nautilus
native scenarios; existing native suite 9 passed. JavaScript 81 passed.
Overlapping environment runs are not additional independent tests. macOS untested;
GitHub Actions remains manual-only. All runtime evidence stays ignored by Git.

Market-only capture currently running:
`orderflow-20261013T033427Z-4d680f1e`, MNQZ6, connection
`6bcbc207dc604899be009d485158ff41`. Initial history has 334 completed same-session
bars with no missing minutes. Completed-startup-candle bridge is available at
03:35:02.445576 UTC and supplies the full 03:34 minute in a separate hashed
sidecar. Original history, partial live candle and raw receipts are preserved.

Current matching-code experiment: `combined-20261013T034608Z-4d5db9c7`.
Actual six-role reviews completed at 03:47:10, 03:48:01 and 03:49:01 UTC. Kronos
used 128 contiguous candles including the repaired minute; the Master Desk
visibly shows matching forecasts, role reports and rejection reasons. The first
review's full composite was rejected for mixed Qwen direction; later moves were
below the fixed cost threshold. Do not force trades to obtain acceptance.

Live-check repairs: bounded Windows status replacement retry (not order/inference
retry), sanitized failure diagnostics, compact model response generation without
increasing the 768-token budget. Earlier failed/cancelled reviews and experiments
remain. They cannot be laundered into matching-code shadow acceptance.
Independent review also fixed exact replay-decision binding and current-source
fault checks immediately before dispatch. See report for tests and limitations.

Next: inspect capture finalization and run native quote replay using the current
frozen decisions. Require a nonempty, flat, uncensored full-composite result before
requesting fresh combined account preview/local arming. More observations may be
necessary; zero candidates is not a software reason to relax the policy. Maintain
the separate 15-session research/holdout requirements; no campaign rerun or new
eligible-session assertion was made during this buildout. Continuous recorder
rotation/reconnect and automatic strategy synthesis/promotion remain follow-ups.

The local viewer is at http://127.0.0.1:18772/. The research observer runs via
the optional environment; log files end in `combined-advisory-v7-out.log` and
`combined-advisory-v7-error.log`. Preserve the running collector. To start the
future combined Practice preview, first stop the separate advisory/collector
after they finish; the new runner must own its one shared market connection.

## Depth-aware Qwen + earlier-session history verified - October 12, 2026, 16:22 HST

Current branch: `codex/tradingagents-supervisor`, this repair follows `1bc34e8`.
This entry supersedes the unresolved depth/context notes in the previous entry.
Trading, strategy, risk, Practice and account permissions remain unchanged.

Proven causes and repairs:
- A depth event led local receipt by 2.091 ms; the collector had already waited,
  but depth ignored recorded processing availability and latched FUTURE_EVENT_TIME.
  Research now honors that causal availability within the existing one-second
  bound, without rewriting event/receipt times. Strict defaults remain intact.
- One local message contained five intermediate crossed/locked states but a
  valid completed book. Research publishes only validated complete messages;
  real completed-book crossing and transport/identity faults still fail closed.
- Live byte prefixes often ended inside a message. One committed depth copy is
  now projected with its original side clocks, receipt watermark and pending flag.
  It expires normally; current stale/invalid states cannot be hidden by the copy.
- Qwen conflated empirically ready depth with missing provider verification.
  Prompts now distinguish these and assess each available evidence channel.

Earlier-session history: collector-only `History/retrieveBars` permission,
one bounded request before streaming, immutable CSV/sidecar, same-contract/session
and hash/availability validation. No historical trade flow, exact session VWAP
or depth is inferred, and no trading calculations are seeded from this context.

Real verification:
- Preserved `orderflow-20261013T012808Z-29dbbed4`: 492,825 receipts (419,970 depth,
  27,578 quotes, 45,277 trades), 30,042 ready and 38 warming complete messages,
  no remaining depth fault. SHA-256 unchanged:
  `17a62ffceb08643d57200e7a9c60b96da844130cfcc6815f799ecb06dccea216`.
  Final replay evidence: ignored `reports/depth-committed-publication-audit.json`.
- New market-only capture `orderflow-20261013T021019Z-f78f1027` fetched 250
  same-session minute bars, 22:00 UTC to 02:10 UTC, zero missing expected minutes.
  History source hash:
  `55e5f6233e9ee3f92075617515d04b33b1c6938bc78dd92d00ec6fc2269a610e`.
- Actual six-role cycle `team-20261013T022035Z-b4dab916` completed using ready
  empirical depth plus that historical context. Flow cited L1 imbalance -0.11;
  manager discussed it. All six returned mixed opinions, not blanket unknown.
  These are transient unvalidated opinions, not performance or entry approval.
- Browser visibly showed Depth ready, Earlier session 250 bars / available,
  changing buy/sell pressure and all six reports. Screenshot retained at
  `MNQ-Pilot/reports/depth-qwen-live-verified.jpg` (ignored).

Validation: Windows full suite 1,137 passed, 0 failed, 0 errored, 2 optional
Nautilus skips (1,139 total); all 80 JavaScript tests passed. After final prompt
clarification/compact JSON encoding, all 20 advisory tests passed again, including
the worst-case multilingual reports + twelve candles + history prompt bound.
The initial sandbox-only test invocation hit Windows temporary-directory access
errors; normal-permission verification passed. macOS was not run.

Files: `pilot/projectx_depth.py`, `pilot/empirical_depth.py`,
`pilot/orderflow_workspace.py`, `pilot/orderflow_collect.py`,
`pilot/research_session_context.py` (new), `pilot/research_live.py`,
`pilot/research_team.py`; `dist/desk.js`, `dist/index.html`;
`tests/test_orderflow_integrity.py`, `tests/test_research_live.py`,
`tests/test_research_session_context.py` (new); this handoff,
`CURRENT_ARCHITECTURE.md`, `MIGRATION_ROADMAP.md`, `LIVE-ADVISORY-TEAM.md`.

Operation: read-only viewer at http://127.0.0.1:18772 and local advisory remain
running. The active collector was not stopped/restarted during this repair and
retains its bounded 30-minute duration. No orders were enabled, no runtime data
rewritten/deleted, no campaign rerun or new eligible-session claim. Runtime
evidence remains ignored by Git; publish only this feature branch, no merge.

Remaining limits: depth is empirically useful, not verified exchange continuity
or snapshot completeness. Earlier history is a startup OHLCV summary; recent
capture candles/tape are separate, not a reconstructed continuous session.
Model prose can still misstate timeframes, classification or implications; do
not interpret role agreement as independent validation or calibrated confidence.
Next work remains qualified session collection and independent research evaluation;
sustained collector rotation/reconnect is separate work. No live promotion.

## Continuous advisory + compact desk - October 12, 2026, 15:54 HST

Current work stays on `codex/tradingagents-supervisor`, based on `2b6f0a8`.
The user requested continuous reviews and less clutter and explicitly approved
60-second classified buy/sell pressure shares. Read the following as the latest
state; older five-minute cadence and original-map descriptions below are history.

Implemented: continuous shared-market observation (~2-second reader polls),
new-candle Qwen review no faster than 60 seconds, one serial worker/no backlog,
and a service-level MONITORING/REVIEWING display rather than a completed-service
label. Each six-role cycle is still bounded and its opinion expires after 180s.
The daily local profile now permits 8,640 calls / 130,000,000 conservative UTF-8
input-byte plus output-token reservations. It retains/counts existing reservations,
uses dated folders for new reservations and never resets spending on restart.
Manual research limits and unknown-completion stops are unchanged. Archive
projection reads the newest 20 reviews without deleting older evidence.

Main view: classified buy/sell pressure, observed 60-second price movement,
observed ATR, depth availability, Qwen direction/wait opinion, actual six-role
neural labels/activity and compact role summaries. Full reports remain clickable;
legacy paper/history/research panels remain in a collapsed section. Archives
never acquire current advisory data. Pressure is a display transform of the
shared ready delta ratio: buy=(1+delta_ratio)*50, sell=100-buy. All 60-second
volume must be classified; missing/stale windows show no percentage. It is not
calibrated sentiment or a forecast/regime classifier.

Live verification on the untouched active capture
`orderflow-20261013T012808Z-29dbbed4`: real six-role reviews
`team-20261013T015050Z-e76157d9`, `team-20261013T015152Z-853ef42f`,
`team-20261013T015252Z-42453723` completed. Starts were ~60–62 seconds apart;
subsequent cycles took ~20 seconds. At 01:52:01 UTC the browser displayed
56.2% buy / 43.8% sell, rising 12.5 points/60s, observed ATR 12.35; by 01:53:34
pressure was 45.2%/54.8% and price change -13 points. These are transient examples,
not performance evidence. Depth remained unavailable/invalid. Source catch-up
on restarting the reader took about one minute, with values withheld until fresh.

Validation: Windows full suite 1,131 passed, 0 failed, 0 errored, 2 optional
Nautilus skips (1,133 total). Advisory focused suite 20 passed; browser tests
80 passed. macOS not tested. Existing Qwen semantic issues (partial VWAP called
session VWAP, imprecise time descriptions) remain unvalidated model commentary.
No strategy/risk/order behavior, collector limits, captures or existing databases
changed. The read-only viewer uses its normal separate isolated database.

The advisory process remains active and waits for fresh market-only captures.
The collector still has its existing 30-minute limit; this work does not authorize
an unbounded broker connection. When capture ends, live numbers/opinions withdraw;
new eligible capture data can resume observations without restarting the service.
Long-running collection/rotation and sustained-session validation remain follow-up
work, not claims of this change. No Practice activation or orders.

Newly confirmed depth fault: the first raw depth receipt in the current capture
(line 1) has event 01:28:10.159844 vs local receipt 01:28:10.157753 UTC, a
2.091 ms lead. `projectx_depth` rejects any future event time and latches invalid.
Later pending-group projection can obscure this first fault. Qwen additionally
overgeneralizes missing depth into no directional opinion even for ready price/
trade-flow evidence. User requests resolving depth/Qwen and broader earlier-day
Topstep candle context; these are next work, not fixes in this UI checkpoint.

## Actual live Qwen reviews verified - October 12, 2026, 15:40 HST

Capture `orderflow-20261013T012808Z-29dbbed4` is actively receiving MNQZ26 data.
First successful advisory cycle `team-20261013T013403Z-469beef2` used the frozen
01:34:03.701160 UTC prefix, six completed candles and the shared feature view.
All six real pinned Qwen calls completed at 01:34:34.739264 UTC (~31 seconds).
The browser visibly transitioned through Market structure RUNNING and then all
six COMPLETED reports, including bull/bear debate and manager `no_proposal`.
The dashboard withdrew the manager proposal and marked the first report STALE
at its three-minute expiry. Without intervention, cycle
`team-20261013T013903Z-a51833b6` started 01:39:03.993498 UTC and completed at
01:39:31.742818 UTC using 11 completed candles. All six reports and its manager
`no_proposal` visibly refreshed. Total: **12 actual calls / 2 completed cycles**,
with the five-minute cadence observed. This verifies repeated live data -> local
inference -> dashboard cycles and expiry, not sustained/reconnect certification,
strategy value, calibrated entry timing or trading approval.

The initial 01:29 attempt failed before any inference: `python -m` loaded a second
`LiveLimits` class under `__main__`, failing the canonical instance guard. The CLI
now constructs the canonical service. Regression reproduces module entry, not
just imported class tests. Original snapshot, cooldown and failure report remain
under ignored `reports/research-team/`; no budget reset or failed-evidence deletion.
The successful retry used a new snapshot after the original five-minute cooldown.

Feedback is now directly below the neural field, ahead of the forward heatmap;
evidence/model metadata is collapsed. Browser ordering and all six report texts
verified. Collecting and inference continued while only the isolated viewer
restarted. The original top-level neural map still represents its own recorded
operational components; six advisory role cards show this Qwen team's work.

Data/model limitations: depth is explicitly invalid with `FUTURE_EVENT_TIME`;
depth features remain unavailable. The model describes observed downside pressure
and advises waiting, but this is unvalidated commentary. The bull report cites
an older candle's observed VWAP as a potential level without clearly dating it;
do not treat it as current/session VWAP. The second manager also incorrectly
calls partial-capture observed VWAP "session VWAP" despite prompt restrictions.
This is retained model-quality evidence, not validated market terminology. Preserve this quality issue for the next
advisory-quality review. No automatic retuning or promotion. Collector remains
bounded and untouched. This additional recording is in the same futures session;
no new eligible-session count or campaign evaluation is claimed.

Windows: **1,128 passed / 0 failed / 0 errored / 2 optional skips** (1,130 total).
Advisory: **17 passed**. Frontend: **79 passed**; 9 static frontend checks passed
after the layout change. macOS remains untested. Branch
`codex/tradingagents-supervisor`, parent `bacbf58`; corrective feature publication
only, no merge. All strategy/risk/order behavior remains unchanged.


## Live check preparation and freshness clock correction - October 12, 2026, 15:28 HST

The user said they would start a fresh market-only capture. Before the first
review, inspection found that automatic scheduling compared the snapshot's as-of
with a poll clock sampled before the receipt read. This could reject all real
fresh snapshots as future data. The real-time clock is now sampled after the
read; explicit test/replay clocks stay unchanged. Added a regression with a
snapshot produced after poll start. No strategy, risk, order or collector change.

Windows full suite: **1,127 passed / 0 failed / 0 errored / 2 optional skips**
(1,129 total); advisory suite **16 passed**. Prior frontend **79 passed**, unchanged.
Service stopped gracefully and restarted with the correction. It reports
`waiting_for_fresh_data`. No new capture or collector process had appeared as of
15:28 HST; actual live Qwen review is still pending. Do not reinterpret the older
post-run review as a live validation. The user must start
`MNQ-Pilot/Collect-Orderflow-Research.cmd` and enter credentials locally.

Branch `codex/tradingagents-supervisor`, parent `0e4a84f`; this corrective checkpoint
is published separately without merging. All existing runtime evidence is retained.


## Automatic local advisory team - October 12, 2026, 15:23 HST

Branch `codex/tradingagents-supervisor`, parent `08ef01b`. Resolve the final
checkpoint with `git log -1 -- docs/SESSION-HANDOFF.md`. Feature publication only;
no merge. User confirmed Astra High and approved automatic live observational
market-direction/entry-condition commentary while leaving trading unchanged.

Implemented six Qwen roles: market, flow, quality, bull, bear and manager. The
first three assess independently; debate consumes retained bounded report
excerpts. One reader plus one serial worker, frozen receipt-prefix snapshots,
shared inference lock, durable cooldown/deduplication and separate automatic
budget. Five-minute cadence; 24 complete cycles/day maximum; three-minute report
expiry. Known stale/source changes cancel remaining work; uncertain inference
retains lock and requires review. No broker access, live promotion or weight
updates. Invalid depth remains unavailable. [Detailed report](LIVE-ADVISORY-TEAM.md).

Read-only research desk at http://127.0.0.1:18772/ now has committed reusable
launchers. The opt-in advisory service is running in the background, waiting for
fresh market-only data. Its graceful-stop/restart and displayed waiting status
were verified. Use `Stop-Automatic-Research.cmd` to stop this service safely.
It does not start the collector or log in to Topstep. A new capture was requested
for actual live Qwen validation; none was active at this checkpoint. Saved
post-run review `team-20261013T005931Z-4f779c43` is not relabeled live.

Windows: **1,126 passed / 0 failed / 0 errored / 2 optional skips** (1,128 total).
Frontend: **79 passed / 0 failed**. New advisory tests: **15 passed**.
Final verification details are recorded in LIVE-ADVISORY-TEAM.md. macOS remains
untested. Full real-feed review/latency and sustained operation remain pending;
do not claim live acceptance merely from offline tests. Continuous collection is
also follow-up work: the 30-minute collector remains unchanged, and longer use
needs bounded recording rotation, disk limits and reconnect/session provenance.

Campaign remains 4 eligible distinct sessions / 117 labels / 11 more needed.
No rerun, training, holdout consumption or new eligible-session claim. Runtime
captures/databases/backups and prior manual-call reservations are preserved.


## October 12 capture verified - October 12, 2026, 14:46 HST

Market-only capture `orderflow-20261013T000039Z-882c4bb2` completed normally at
its 30-minute duration limit, approximately 14:00-14:30 HST. Dated contract MNQZ26;
futures session **2026-10-13**. Preserved **601,672 receipts**: 69,872 trades,
29,013 quotes and 502,787 depth records; 81,635 received volume units conserved.
Full receipt hash/count, scope and identity audit passed; no trade silence observed.
Original recording SHA256:
`0e5db22ca7704bcbd26e4fcbdf0b7d6c6c53ffb3d18dc2197d05dfc47b6ea4f9`.

Depth limitation: final empirical depth is **invalid**, first fault
`CROSSED_CANDIDATE_BOOK` at 2026-10-13T00:06:54.076305Z (14:06:54 HST), depth
receipt sequence 107245, overall prefix receipt 132844. Local transport group 6579,
index 88/270; grouping is not exchange atomicity. Existing fail-closed behavior
withholds depth features after the fault. No repair, fabricated depth, changed
policy or production-certification claim. Root cause beyond the observed crossed
candidate book is not established; retain this as depth-recovery research evidence.

Combined campaign `campaign-20261013T003615Z-e4a0f1b7` explicitly includes all four
market-only recordings. **4 accepted sources / 0 excluded / 0 invalid sources**;
source integrity acceptance is separate from feature/depth readiness. Today adds
30 completed markout labels plus one censored terminal sample. Total:
**117 labels / 4 eligible distinct futures sessions / 11 more required**.
Sessions: October 8, 9, 12 and 13. Dataset SHA256:
`73440cab801c5a27bc47d0590e79d87e4adbb8524cf2fa216c5806b2b13d2583`.
Verified campaign/plan/audit/report hash bindings; status `insufficient_data`.
No fitting, selection, holdout consumption, live promotion or broker orders.
Thirty-minute segments do not establish full-session or synchronized-depth coverage.

Only this handoff changes; code, runtime databases, captures and prior campaigns
remain untouched. No tests rerun for this evidence-only update; prior verified test
results remain as documented below. Branch `codex/tradingagents-supervisor`, parent
`4a16a58`; documentation checkpoint published without merging. Existing capture
reminder remains active; next task is another distinct futures session. Do not count
repeat recordings in the current futures session as additional eligible sessions.

## Local TradingAgents-inspired research team - October 11, 2026, 15:42 HST

Branch `codex/tradingagents-supervisor`, parent `6c09dbd`. This entry is committed
with implementation; resolve final HEAD via `git log -1 -- docs/SESSION-HANDOFF.md`.
Feature publication is authorized; no merge. Live/Practice strategy, risk and
execution remain unchanged; runtime databases, captures and backups preserved.

Implemented shared digest-bound evidence -> six local analyst/debate/manager roles
-> Master Desk reports/inspectors. Workbench options 5/6 connect saved or fresh
Kronos/Nautilus jobs to the supervisor. Original MNQ adaptation of TradingAgents
patterns, not the upstream trading graph. No autonomous promotion or new orders.

Ollama 0.40.3 and Qwen3.5:9b installed outside Git/OneDrive; dedicated cloud-disabled
loopback service, RTX 5070 Ti Vulkan verified. Two real six-role reviews completed;
latest `team-20261012T013740Z-a1699f3a` returns `no_proposal`. First review's unsupported
weight-age speculation remains preserved; prompt clarified. Reports are repetitive;
expert quality and independent debate benefit remain unvalidated. No weights changed.
Today's 12-call UTC budget is consumed, with no reset/bypass. Preview is read-only
at http://127.0.0.1:18772/; normal app shows integration after restart.

Windows: 1,111 passed / 0 failed / 0 errored / 2 optional native skips. Frontend:
78 passed. Optional research environment: 28 passed (native Nautilus plus team).
New team/adapter suite: 19 passed. Actual browser report inspector and
narrow layout verified. macOS untested. Fixed static query-path serving and a
Windows timestamp-sensitive test fixture; production trading behavior unchanged.

Read [full implementation, installation caveat, evidence and changed files](TRADINGAGENTS-SUPERVISOR.md).
Cohort remains 3 eligible sessions / 87 labels / 12 more required. Continue existing
capture reminders. Next: qualified history, independent sessions, frozen
forecast-to-policy methodology and local analyst quality evaluation before claims
of strategy improvement or later forward promotion. Existing Practice gates stay.

## Learned research foundation - October 11, 2026, 15:02 HST (October 12, 01:02 UTC)

Branch: `codex/learned-strategy-research`, based on clean `8a08f2d`.
This entry is committed with the implementation; resolve its exact checkpoint via
`git log -1 -- docs/SESSION-HANDOFF.md`. Feature publication is authorized; no merge.

Implemented isolated Kronos-small local inference, causal candle evidence import,
baseline forecast comparisons, sampled paths and immutable failure/result evidence.
Implemented an actual NautilusTrader 1.231.0 offline one-round-trip prototype with
subsequent-bar timing, native fees, separate slippage sensitivity and unresolved
state retention. Separate optional Python 3.12 environment and local workbench
launchers are ready. Normal app dependencies and trading behavior are unchanged.
TradingAgents was researched as requested: recommend a slow analyst/debate/manager
layer; no dependency, paid service, broker wiring or autonomous promotion added.

Read [implementation, exact changed files and operating commands](LEARNED-STRATEGY-RESEARCH.md)
and [TradingAgents assessment](TRADINGAGENTS-ASSESSMENT.md) before continuing.
Real captured data: 29 completed candles from `orderflow-20261011T234211Z-3648ec97`.
Real CPU Kronos check: 4 windows, 16-context/2-horizon, two paths; identical seeded
predictions on repeat. Close MAE 4.203857 points versus persistence 3.4375 and drift
3.279167: **worse than both simple baselines in this small exposed sample**.
No training or edge claim. Nautilus simulated two fills, flat with no open orders;
native net -$16.50, separate cost sensitivity -$17.50. This is plumbing evidence,
not a candidate strategy. Sources and runtime databases were not changed.

Windows core suite: **1,091 passed / 0 failed / 0 errored / 2 skipped** (1,093 total).
The two skips intentionally require opt-in native Nautilus dependencies. Separate
research environment suite: **9 passed / 0 failed / 0 errored / 0 skipped**, including
both native cases. Frontend: **75 passed / 0 failed / 0 skipped**. Asset/source/result
digests, dependency consistency and local workbench startup checked. Two preexisting
stale UI assertions were corrected for the previous layout/copy change. macOS is
untested; its scripts are supplied without a compatibility certification.

Current research cohort is still **3 eligible sessions / 87 labels / 12 more needed**.
Existing Sunday-Thursday capture reminders continue; no duplicate capture started.
Next: collect independent sessions and longer dated-contract OHLCV history; freeze
the cost-aware forecast-to-policy protocol before strategy evaluation, fine-tuning
and later frozen forward shadow. TradingAgents supervisor integration is proposed
follow-on work. Preserve historical model exposure, costs and holdout separation.
Original confluence method remains unchanged. No new Practice execution authorized.
This foundation does not complete multi-session validation or the autonomous buildout.

## October 11 capture verified - October 11, 2026 HST

Market-only capture `orderflow-20261011T234211Z-3648ec97` completed normally
at the 30-minute duration limit. Futures session: **2026-10-12**. Preserved
278,688 receipts: 28,290 trades, 18,648 quotes and 231,750 depth records;
received volume 36,931 is conserved. Receipt hash/count and identity audit passed;
no trade silence observed; final empirical depth ready. Exchange continuity,
synchronized depth and full-session coverage are not certified.

Combined campaign `campaign-20261012T002456Z-117a6b47` explicitly includes the
previous two sources plus this capture. All 3 sources accepted; 0 excluded/invalid.
Result: **87 labels / 3 eligible distinct sessions / 12 more required**.
Sessions: October 8, 9 and 12. Existing method and costs unchanged; status remains
`insufficient_data`. No model fit, holdout consumption, promotion or broker orders.
Original captures and prior campaign outputs remain intact. Campaign completed
successfully and its status hash bindings were verified. No code changed or tests
rerun for this evidence update. Next: collect another distinct futures session.

## Field-first dashboard layout - October 9, 2026 HST

Branch `codex/orderflow-neural-workspace`, parent `03bf3e6`. Neural field is now
first beneath the page header and uses the full content width. Agent selection
opens the existing inspector inside the field; Close/Escape dismiss it and
restore focus to the selected agent. Evidence-lane selections also open it.
Explanatory hero content is retained in collapsed workspace context below the
summary/navigation; the shared source notice is retained near the page footer.
CSS and desk-script versioned URLs ensure existing browser caches update.

Changed: `MNQ-Pilot/dist/index.html`, `style.css`, `desk.js`, and this document.
Frontend suite: **75 passed / 0 failed / 0 skipped**. Static browser preview
verified initial visibility, full-width field, agent popup and Escape/focus return.
No backend, trading, research or runtime evidence changes. Backend suite not rerun;
macOS untested. Research collection remains the next substantive task.

## Continuous neural field animation - October 9, 2026 HST

Branch `codex/orderflow-neural-workspace`, parent `a3248a5`. The neural field
now continuously circulates colored particles along bounded connections while
the Master desk is visible, including when no recorded frames arrive. Ambient
motion never creates agent activity records; larger evidence flashes remain
attributed to actual records/playback. Pause, reduced motion, hidden-tab suspension
and renderer cleanup remain intact. Trading and research behavior are unchanged.

Files: `MNQ-Pilot/dist/neuron-field.js`, `MNQ-Pilot/dist/index.html`,
`MNQ-Pilot/tests/test_visual_frontend.js`, and this handoff.
Frontend suite: **75 passed / 0 failed / 0 skipped**. Browser visual check used
a static loopback preview with no backend or broker connection. Backend tests
were not rerun for this UI-only change; prior 1,071 Windows passes remain the
latest backend result. macOS not tested. Next research task remains collecting
13 additional eligible futures sessions; this visual change does not add evidence.

## Research corpus scaling - October 9, 2026 HST

Branch `codex/orderflow-neural-workspace`, parent `ef6bbff`. The user approved
fixing corpus capacity and continuing toward research/forward validation.
The existing streaming reader now separates raw corpus (8 GiB combined,
512 MiB/source, 100 sources) from derived evidence (512 MiB encoded,
500,000 accepted/rejected observations). Remaining row/byte budgets are checked
during extraction. Campaign plans record limits. No new feature/calculation path,
cache, altered research rules or source rewriting. See
[scaling report](RESEARCH-CORPUS-SCALING.md).

Verified real campaign `campaign-20261010T002311Z-b509273d` reproduces the prior
93,601-byte dataset exactly, including its digest. Result: 57 labels, 2 eligible
sessions, 13 more required. Both original captures pass revalidation; no model
fit, holdout consumption or fresh shadow claim. Next: collect additional distinct
market-only sessions, select the explicit cohort in Research-Workbench, and run
unchanged chronological evaluation before freezing a model for later live shadow.

Windows full suite: **1,071 passed / 0 failed / 0 errored / 0 skipped**.
This includes seven new resource-boundary tests and the existing source mutation,
identity, depth, research and shadow regressions. No frontend changes; prior
74 JavaScript passes remain applicable. macOS untested; Actions manual-only.
No broker launch, account arming, strategy/risk change or model promotion.

The capacity prerequisite is resolved within these explicit bounds. Independent
market sessions and a selected frozen model remain necessary for real forward
validation; synthetic 15-session tests establish software behavior only.

## Multi-session campaign - October 8, 2026 HST

Branch `codex/orderflow-neural-workspace`, parent `15473ad`. User authorizes
multi-session research and forward validation. Combined market-only campaign
`campaign-20261009T035503Z-520b3071` completed: **57 labels / 2 eligible sessions /
13 further sessions required**. Sources are the two finalized orderflow captures
dated futures sessions 2026-10-08 and 2026-10-09. Full audit: 2 accepted, zero
excluded/invalid, 800,871 receipts, 111,711 trade-volume units conserved. Original
bytes unchanged. Old invalid depth stays unavailable; no synthetic substitutes.

The research result is insufficient data; no model fitted/selected, no holdout
consumed and no shadow launched. Forward validation needs a frozen eligible model
and later fresh market evidence. All 49 focused research/shadow tests pass, zero
failures/errors/skips. No application code/trading changes; prior full-suite
1,064 Python / 74 JavaScript result remains. macOS untested, Actions manual-only.

See [protocol, results and capacity prerequisite](MULTI-SESSION-VALIDATION.md).
The two captures use 446,255,585 of the 536,870,912 raw-input byte bound; bounded
audited aggregation must be implemented/tested before a larger corpus exceeds it.
Do not truncate/delete original depth or loosen guards to pass research. Next:
additional distinct-session market-only collection and scalable corpus handling,
then unchanged chronological research and fresh frozen-model shadow validation.
No new broker session, arming or orders occurred.

## Fresh depth capture finalized and verified - October 8, 2026, 17:54 HST

Branch `codex/orderflow-neural-workspace`, parent `4aca0f2`. Capture
`orderflow-20261009T031646Z-542aca2c` stopped normally at 17:46:48 HST
(`duration_limit`, market-only, broker orders disabled). Full read-only audit:
**1 accepted / 0 excluded / 0 invalid**, no blockers. All 197,139 receipts and
126,998,583 bytes match the final hash: 17,377 trades, 14,998 quotes, 164,764 depth.
All 20,377 received trade-volume units are conserved across profile/footprints.

Final archived empirical depth is READY: 18,564 complete transport groups,
zero pending elements, no first fault and no recovery required. Receipt identity,
continuity and grouping pass; no observed trade silence or rejected trade records.
This closes the pending final-capture audit and confirms this fresh-connection
recovery run. It does not prove exchange snapshot completeness, atomicity or
unattended broker management. The UI correctly labels the stopped run ARCHIVED.

Original files preserved. Detailed hashes/evidence in
[depth report](DEPTH-RECOVERY-WORKBENCH.md). No code changes or new test run;
prior 1,064 Python / 74 JavaScript passing remains the software checkpoint.
No campaign/model fitting or holdout consumption this turn. The new archive is
futures session 2026-10-09; it has not yet been converted into labeled campaign
examples. Next: explicit multi-session research campaign/continued independent
collection, then frozen shadow evaluation and separate promotion/Practice gates.

## Depth integrity and guided workbench - October 08, 2026, 17:30 HST

Branch `codex/orderflow-neural-workspace`, parent `3712e2a`; the commit containing
this section is the new checkpoint. See [investigation and operating guide](DEPTH-RECOVERY-WORKBENCH.md).
The old capture's sole observed lock clears on the next depth receipt, but its
missing transport identity cannot establish atomicity. Strict invalidation is
preserved. Independent transport validation now catches gaps even after a book
fault, rejects incomplete groups at archive/dataset boundaries and withholds
partial live groups. Session rollover cannot clear a latched book fault.
Feature schema is `orderflow-workspace-v2-depth-integrity`; old models cannot
silently inherit the changed eligibility rules.

A user-started fresh connection, `orderflow-20261009T031646Z-542aca2c`, visibly
displayed READY empirical depth with 60 levels and thousands of complete local
transport groups. This is prefix evidence, not final archive acceptance or an
exchange snapshot guarantee. Preserve the running market-only collector and its
evidence. No broker launch, account arming or order changes occurred.

Use `MNQ-Pilot/View-Flow-Workspace.cmd` for the read-only chart and
`MNQ-Pilot/Research-Workbench.cmd` for explicit archive selection/audit/campaign,
actual TradingView CSV reference import and explicitly selected frozen shadow
evaluation. Corresponding macOS launchers exist but are untested.

Windows: **1,064 Python passed / 0 failed / 0 errored / 0 skipped**;
**74 JavaScript passed / 0 failed / 0 skipped / 0 cancelled**. After the feature
version bump, 32 relevant Python tests passed again. Integrity review passed.
Actions remain manual-only. Trading signals, risk limits and execution unchanged.

Completed v2 campaign `campaign-20261009T032920Z-b6d494e6`: 1 accepted source,
0 excluded/invalid, 30 labels, one eligible session, insufficient data (14 more
required). No fit, selection or holdout consumption. Original bytes unchanged.

The chart/research workflow is usable; full autonomous operation is NOT accepted.
Next: audit the new capture after finalization, collect independent labeled
sessions (15-session minimum before training), supply actual external references
where needed, evaluate frozen shadow evidence, and separately review promotion
and complete Practice management certification. Do not equate replaying the same
session with independent evidence or automatically arm the broker.

## Final market-only capture accepted as evidence - October 08, 2026, 10:09 HST

Branch `codex/orderflow-neural-workspace`, parent `ee13672`. Capture
`orderflow-20261008T191242Z-78a5f395` finalized normally at 19:42:43.728768 UTC
with `duration_limit`, subscriptions acknowledged and broker orders disabled.
Full read-only pipeline audit: **1 accepted / 0 excluded / 0 invalid**, one
observed futures session, no audit blockers. Receipt identity/sequence/clock scope
and trade/footprint volume conservation passed. Independent raw-byte verification
matched the final hash and all 603,732 receipts: 70,240 trade, 30,672 quote and
502,820 depth (2,893 pre-ack / 499,927 post-ack). Original files are unchanged.

The local dashboard reports ARCHIVED, complete read of 319,257,002 bytes and
`finalized_bytes_verified`, with zero conservative timestamp projections. Depth
still reports `invalid / LOCKED_OBSERVED_BOOK`; accepted capture integrity is not
depth-feature acceptance. The known latch and strict recovery policy remain.
This recording predates transport-group metadata, so do not invent group identity.

See the final audit section in [live-check report](ORDERFLOW-PARITY-LIVE-CHECK.md).
No new campaign/model fit, holdout consumption, strategy promotion or broker
activation occurred. Existing research still requires 15 distinct labeled sessions;
this single observed session has not yet been converted into new campaign labels.
Next: investigate depth grouping/recovery under Astra Medium or higher before
changing semantics, then continue independent research collection/evaluation.
No code changes or test rerun for this evidence-only checkpoint; previous results
remain 1,042 Python and 73 JavaScript passing. macOS untested; Actions manual-only.

## Streaming chart viewport fix - October 08, 2026, 09:37 HST

Branch `codex/orderflow-neural-workspace`, parent `0003f37`; this section's commit
is the viewport checkpoint. Incoming candle refreshes previously restored a
timestamp range, which clamped empty chart space and altered zoom. The workspace
now preserves logical zoom/pan coordinates, adjusts the anchor when retained
history rolls, and restores the view after a temporary empty snapshot. First
load, a different source or interval, and the explicit Fit button still fit.
Price-axis autoscaling remains unchanged.

Windows frontend verification: **73 passed / 0 failed / 0 skipped / 0 cancelled**,
including three viewport regression tests. The prior Python result remains
1,042 passed; it was not rerun for this frontend-only fix. macOS untested.
Browser verification retained the zoomed time-axis spacing across fresh live
snapshots (19:37:27 to 19:37:52 UTC), with no console warnings/errors. New-bar
rollover and empty recovery are additionally covered by deterministic tests.
Trading behavior, collector state and runtime data are unchanged. The pending
depth and broader acceptance work in the checkpoint below remains open.

## Shared receipt parity and first live Flow workspace - October 08, 2026, 09:25 HST

Final Windows verification: **1,042 Python passed / 0 failed / 0 errored / 0 skipped**;
**70 JavaScript passed / 0 failed / 0 skipped / 0 cancelled**. Desktop and 390px
mobile visual checks passed. macOS untested; Actions remain manual-only.

Branch `codex/orderflow-neural-workspace`, parent `011ecf6`; the commit containing
this section is the implementation checkpoint. See
[full verification and remaining depth issue](ORDERFLOW-PARITY-LIVE-CHECK.md).

Implemented/tested: shared versioned first-receipt sampling for research/shadow,
per-epoch gap veto with retained rejected evidence, actual delivery freshness,
live growing-file read boundary/clock ordering fixes, actual TradingView CSV
reference import, and integrated read-only buildout readiness. Future collector
launches also retain local transport message/index/count metadata. This is not an
exchange atomicity guarantee. The active collector was not restarted or modified.

User started market-only capture `orderflow-20261008T191242Z-78a5f395` for MNQZ6.
Trades, quotes and depth are flowing. Browser/API verification confirms live
candles/profile and complete fresh prefixes after the reader repairs. The capture
is still in progress at this checkpoint; final manifest/hash audit is pending.
Keep credentials local and inspect output directly. No new broker orders enabled.

Depth is explicitly invalid (`LOCKED_OBSERVED_BOOK`): an ask update transiently
matches best bid, followed by a bid deletion. Direct existing observer replay
reproduces the latch. No integration mismatch was proven. Keep existing policy;
next step is offline transport-group analysis under a separately versioned
hypothesis, not guessed atomicity or silently ignoring the invalid event.

V2 campaign `campaign-20261008T191302Z-17ce8ff9`: 54 labels / one session / zero
policy rejections / one censored ending from the preserved earlier archive.
No trained/selected model or consumed holdout. Minimum remains 15 research
sessions. Previous artifacts, run outcomes and runtime databases are unchanged.

Remaining acceptance: final live-capture audit; depth recovery semantics;
independent multi-session/forward evaluation; actual VWAP/options values;
remaining advanced chart parity; model/strategy-geometry promotion approval;
provider-managed Practice lifecycle and local arming. Software parity is now
verified, but delivery/required-feature constraints remain stricter in shadow.
Do not mark the full project accepted or auto-enable models/orders. macOS remains
untested and cloud Actions manual-only. Feature publication only; no merge.

## Integrated research workflow checkpoint - October 08, 2026, 02:19 HST

Branch `codex/orderflow-neural-workspace`, parent `816ed43`; the commit containing
this section is the new implementation checkpoint. Source publication only,
without a merge. The earlier checkpoints below are historical.

Implemented an immutable capture audit/campaign pipeline, offline analyzer
launchers, read-only campaign and shadow status on the Flow workspace, stricter
frozen-model contract/version/evaluation-session binding, and arrow/ellipse/path/
brush chart tools. See [workflow and acceptance report](ORDERFLOW-NEURAL-WORKSPACE.md),
[pipeline](CONFLUENCE-PIPELINE.md), and [chart matrix](CHART-TOOL-PARITY.md).

Final Windows suite: **1,017 passed / 0 failed / 0 errored / 0 skipped**.
JavaScript: **69 passed / 0 failed / 0 skipped / 0 cancelled**. Desktop drawing
checks and 390px mobile layout passed, with no console warnings/errors. macOS
remains untested; cloud Actions remain manual-only. Read-only preview:
`http://127.0.0.1:18770/orderflow-workspace.html`.

Real campaign `campaign-20261008T121012Z-66e4ba33` audited the preserved Practice
market archive: 35,662 receipts, 42,973 trade volume, unchanged source bytes.
It returned 54 labeled observations / one research session / insufficient data.
No model fitted or selected; no holdout consumed. Campaign/report hash bindings
pass. These archived observations are exploratory and do not certify live depth.

No new `reports/orderflow/` capture has appeared at this checkpoint. The user
previously offered to start `Collect-Orderflow-Research.cmd`; credentials remain
local. Inspect resulting files directly. After a finalized capture, the new
`Analyze-Orderflow-Research.cmd` audits the newest capture only; it does not
silently fall back past incomplete evidence. Multiple finalized captures can be
combined with explicit `--input` arguments. Costs and the 15-session minimum stay
explicit; adding repeated copies cannot create independent evidence.

The entire four-phase project is **not yet accepted**. Remaining: real synchronized
capture validation, at least 15 distinct labeled sessions, versioned research/
shadow sampling and gap-readiness parity, fresh shadow evaluation, actual external
TradingView study/options sources, remaining advanced chart parity, explicit model
and strategy-geometry promotion, and complete provider-managed Practice certification.
The current minute-poll shadow observer does not claim first-receipt training
sample parity. Do not wire its scores into execution under this checkpoint.

Trading, risk and order logic unchanged. No authenticated provider action,
account arming, runtime database modification, or alteration of prior evidence.
New campaign outputs and visual proofs stay ignored; no runtime data is published.

## Flow workspace offline verification - October 8, 2026, 01:53 HST

Branch `codex/orderflow-neural-workspace`, based on `fd703bb`; implementation
checkpoint is the commit containing this section. The common chart toolkit,
receipt-based market workspace, synchronized market-only collector, bounded
confluence/neural research and frozen-model shadow observer are implemented.
See [full build report and file ownership](ORDERFLOW-NEURAL-WORKSPACE.md),
[tool parity](CHART-TOOL-PARITY.md), and [methodology](CONFLUENCE-RESEARCH.md).

Final local checks: 996 Python passed / 0 failed / 0 errored / 0 skipped;
66 JavaScript passed / 0 failed / 0 skipped / 0 cancelled. macOS untested.
Browser desktop/mobile checks passed; cloud Actions remain manual-only.
Preview is the read-only server on port 18770 at `/orderflow-workspace.html`.

The last Practice archive replays 35,662 receipts into 55 candles with verified
final bytes; original evidence unchanged. Research has 54 labeled observations,
one censored ending and only one session, so evaluation returns insufficient data
without selecting a model. New live/provider or profitability claims are unwarranted.

User said they will start `Collect-Orderflow-Research.cmd`; at this checkpoint no
new capture directory had appeared. Inspect `reports/orderflow/` for its result
without asking for credentials or repeatedly asking the user to report completion.
Do not treat the archived preview as a live capture. The collector has no account
endpoints or order permission. Keep the original Practice executor disarmed.

Outstanding: live capture verification, 15+ independent-session research,
fresh frozen-model shadow evidence, actual TradingView study source, options
context source, full advanced drawing parity, model/geometry promotion review,
and full provider-managed Practice certification. Phase 4 is not complete and
the four-phase buildout is not fully accepted. Continue these gates without
resetting prior attempts/losses or bypassing execution protections.

No trading/risk/order rules, runtime databases or prior run files changed.
Feature publication only; no merge. Runtime evidence and screenshots stay ignored.

## Order-flow/neural workspace authorized; prior trade reconciled - October 8 HST

User approves the full four-phase buildout in ORDERFLOW-NEURAL-WORKSPACE.md,
including custom local charting tools, real trade footprints/profiles, multi-factor
research and neural shadow candidates. Implementation is on
`codex/orderflow-neural-workspace` from `fd703bb`. The controller selects GPT-6 Sol
for scoped implementation and Astra for methodology/integrity/execution review.
Full TradingView-equivalent charting is an acceptance target, not a current claim.
Actual TradingView VWAP values require a verified source; locally computed values
must not be relabeled. No new model or broker execution is activated by this work.

The prior Channel10 trade is now financially reconciled using two fresh read-only
broker rounds: 10 MNQ short 31,151.25, native stop fill 31,160.75, gross -190.00,
costs 12.20, net -202.20. The target was cancelled and both rounds confirmed empty
positions/open orders. The preserved resolution identifies interrupted management,
excluded from automated-strategy rankings but included in actual cumulative P&L.
Original run artifacts are unchanged and reservation bytes are archived. One
attempt/one loss count for the session; cumulative recorded net is +253.40.
Approval remains disarmed. This is not proof of complete automated management.

Sections below are historical checkpoints and are superseded by this state.

## Channel10 acknowledged parent requires recovery - October 8, 2026 HST

The overnight run halted at 00:30:02 HST after one acknowledged 10-MNQ Channel10
short limit entry. The first post-ack read showed no history/trades/position but
exactly the matching working parent in open orders. Current exposure is unknown:
the order may have filled after halt. Automatic expiry/management is stopped.
No resend, cancellation or restart. Channel10 retains ownership and the account
reservation. Original evidence remains intact; prior approval archived/disarmed.

V15 repairs the omitted working-parent-only case in the existing bounded initial
history visibility guard. The exact saved snapshot now waits read-only; all
identity fields/zero-fill checks, eight-second deadline and normal 15-second
entry expiry remain. Full provider management is not certified. Read-only recovery
launcher is open for local credentials; inspect its next saved result directly.
Do not arm or release reservation before actual order/fill/account reconciliation.
960 Windows Python tests passed, zero failed/errored/skipped. Frontend unchanged;
macOS untested. The actual saved failing snapshot reproduces the new bounded wait.
[Details and changed files](PRACTICE-WORKING-PARENT-VISIBILITY.md).

## Timing reliability v14 implemented - October 7, 2026 HST

User authorized repairs before tonight's Practice test. Untimed unchanged BBO
patches are now diagnostic no-ops without refreshing prices/ages; changed or
invalid untimed values still fail. A bounded FIFO market-event clock wait delays
bar/signal processing until original timestamps are locally eligible. It does
not queue suppressed signals or relax the two-second freshness gate. Specific
entry gate codes and pre-intent drift rejection prevent an ordinary missed
setup from unnecessarily stopping the runner. Strategies and risk limits unchanged.

956 Windows Python passed (275 Practice), zero failed/errored/skipped; macOS
untested; frontend unchanged. Saved failing quote tail and all 9,336 live-phase
receipts pass targeted scheduling replay with identities intact/no early
processing. Original data preserved. No claim of counterfactual profitable trades.

No executor/reservation was active before edits. Prior approval archived and
v14 manifest initially disarmed. Ten-minute provider preview completed at 23:20
HST October 7: 90 minutes seeded, 196 account readbacks, no feed fault/reset,
unchanged balance and flat final exposure. All 6,376 post-bootstrap receipts
processed without future-time use; max local age 106 ms; 771 clock waits.
One Channel10 candidate passed plan selection. Preview did not exercise the
dispatch gate (last completed read at selection was 2.86 seconds old); do not
claim that an order would have been sent or filled.

Reviewed startup approval expires 00:06:07 HST October 8. Execution launcher is
open for local credentials/confirmation plus fresh matching preflights. Current
session counts are zero attempts/losses, cumulative historical net +455.60.
After local confirmation, execution was verified running/observing at 23:37 HST
October 7 with 90 minutes seeded and deterministic entry permission enabled.
This confirms startup, not a completed managed trade. Inspect run files directly
before changing code or starting another provider connection.
No automatic restart or new architecture phase. Full provider trade management
remains unverified. [Repair details/files](PRACTICE-TIMING-REPAIR.md).

## Overnight run stopped; two defects isolated - October 6, 2026 HST

Current actual state supersedes the running observation below: the overnight
executor stopped at 02:35:54 HST, about eight minutes after scanning began.
CONNECTION_FAULT was caused by an unchanged bestAsk quote patch with lastUpdated
but no timestamp. Its saved sanitized sequence reproduces the fatal parser error.
Three Channel10 signals were blocked before the stop; each signal timestamp was
56–68 ms ahead of the local observation clock and independently fails the entry
gate as Signal expired. Generic gate labels do not reveal possible additional
earlier blockers. No Band/EMA candidate observations occurred in this interval.

Zero order attempts; 150 broker readbacks; final account flat and balance
unchanged. No reservation remains. Earlier three attempts, one loss and +455.60
net remain historical account evidence. No restart, code/risk change or new
provider connection during this investigation. Working source is still the
previously tested version (945 Windows Python passes; no new full-suite run).

Next is a Medium-or-higher feed/timing reliability repair, preserving freshness,
account ownership and existing signal/risk geometry. See exact reproductions,
limitations and proposed bounded repair in
[overnight stop investigation](PRACTICE-OVERNIGHT-STOP-INVESTIGATION.md).

## Provider startup recovery and manual-only CI - October 6, 2026 HST

The overnight launch blocked at 02:12 with ProjectXError before completed
preflight or any order attempt. Exact cause was not retained by the old
diagnostic. Sanitized provider stage/code reporting is now implemented. Fresh
02:21 read-only recovery passed all eight validations with empty exposure and
unchanged balances. A strict version-6 proof reconciled the zero-order startup;
original files are byte-identical and reservation bytes archived. Prior three
attempts, one loss and +455.60 cumulative net remain. No broker orders sent.

Old overnight approval archived/disarmed. Updated-code read-only preview passed
at 02:25 HST: 90 seeded minutes, 19 account readbacks, 1,064 recorded receipts,
fresh prices, flat exposure, unchanged balance and no feed fault or orders.
Reviewed startup source/baseline approval expires 02:55:56 HST. The user completed
local credentials/confirmation. Execution was verified running/observing at
02:28 HST, with 90 minutes seeded, all three candidates history-ready, no feed
fault and no entry owner. Deterministic entry permission is enabled. Inspect the
current local run before starting any other provider client or changing code;
this is a point-in-time startup observation, not full-trade certification.
Three additional attempts remain, with one further loss reaching the two-loss
stop. No counters reset. The original startup cause and continuous post-fix
broker management remain unverified. Inspect saved results directly; the user
does not need to relay routine run completion or console status. Ask only for
necessary local credentials/setup or a decision outside existing authorization.

945 Windows Python passed, zero failed/errored/skipped; Practice subset 264.
Frontend unchanged (last JS 47 passed); macOS untested. On the current feature
branch, Offline acceptance is now manual-only per user approval, published in
9e7d01a. Cloud job failure cause was not independently inspected. Local checks
and private Git pushes continue; no paid Actions usage was enabled.
[Recovery report/files](PRACTICE-PROVIDER-STARTUP-RECOVERY.md) and
[CI scope](CI-MANUAL-ONLY.md). No next architecture phase started.

## Approved overnight Practice profile implemented - October 6, 2026 HST

User approves a separate six-total-attempt, six-hour Practice profile despite the
pending provider validation of the post-entry fix. V13 adds overnight-v1, allowed
only with the three-candidate experiment and its exact frozen bounds. Standard
historical/current policies stay three attempts/two hours. No candidate, geometry,
sizing, loss limit, two-loss stop, native protection, hold/expiry, session or broker
uncertainty boundary changed. No daily counter reset or automatic restart.

Last reconciled account path: three attempts, one loss, +455.60 cumulative net.
Thus three additional attempts remain, but one more loss stops the session.
Separate overnight read-only preview passed at 02:11 HST: 90 minutes seeded,
20 account readbacks, fresh market data, flat exposure and unchanged account path.
Original disarmed manifest was archived; exact source/baseline approval now expires
at 02:41:57 HST. Test-Practice-Overnight.cmd is open for local credentials and
confirmation. No execution start or order submission is yet established.
The execution console explicitly identifies the profile, used counts, exact
limits and separate overnight confirmation. Credentials remain local.

933 Windows Python tests passed, zero failed/errored/skipped; Practice subset 252.
Frontend unchanged; last JS suite 47 passed. macOS untested. Existing
runtime evidence/proofs are preserved. Post-fix broker management remains
live-unverified; overnight permission is not certification. Genuine uncertainty
halts still leave native protection in place and require operator reconciliation.
No new architecture phase or funded/live activation.
[Report and files](PRACTICE-OVERNIGHT-PROFILE.md).

## Post-entry visibility fix; short loss reconciled - October 6, 2026 HST

The corrected short payload was accepted and filled. The first sequential read
had empty historical orders/trades but later endpoints showed a full position
and two matching native exits. The strict parent lookup halted. V12 adds a narrow
8-second initial read-only visibility grace anchored to dispatch; ownership stays
locked, no order is resent and no cancel/close is authorized during ambiguity.
Unknown P&L/exposure is labeled accordingly. Conflicting or persistent evidence
still halts. Regression tests verify normal completed trades return to scanning.

Fresh recovery proved the native stop filled, target cancelled and account flat.
Version-5 interrupted-management reconciliation retained original evidence and
archived reservation bytes. The actual net loss is -117.20; cumulative net +455.60,
three attempts and one loss used this trading day. Approval is disarmed and
its previous manifest archived. Ledger includes the loss but
excludes interrupted management from automated strategy rankings. No reset/restart.

User chose KEEP CURRENT LIMITS until a full trade is managed successfully. No
attempt/duration/risk expansion or overnight activation. Next: supervised provider
validation in a session with remaining capacity, with fresh normal preflights,
source hashes and local confirmation. Do not bypass the exhausted current-day cap.
The earlier separate post-fill ValueError remains unconfirmed. Corrected short
broker acceptance and native stop fill are evidenced; post-fix management is not.
927 Python / 47 JS passed, no failures/errors/skips; Practice subset 246. macOS
untested. [Details and files](PRACTICE-ENTRY-VISIBILITY.md).

## Expired preflight-free startup reconciled - October 6, 2026 HST

The launcher waited past its approval expiry, then correctly blocked before
preflight or any order attempt. It retained a reservation without FINAL. A narrow
version-4 offline proof now covers exactly this expiry case, requiring empty
receipts, plan/blocked-only journal, no preflight/FINAL, fresh two-round empty
broker evidence and prior account continuity. The actual recovery passed all
eight validations and four unchanged balance observations. Proof was written,
reservation bytes archived and original run files verified unchanged. Account
profit and two daily attempts remain intact; one attempt remains. No order sent.

919 Windows Python tests passed; 0 failed, errored or skipped (238 Practice).
Frontend unchanged; last JavaScript suite remains 45 passed. macOS untested.
Next: renew reviewed local source/baseline approval and open the user-confirmed
team execution launcher. The runner must still obtain fresh matching broker
preflights and market warm-start; expiry and all trading safeguards remain.
Corrected short-target acceptance/fill and earlier post-fill ValueError remain
unverified. This recovery does not certify either or authorize a new phase.
[Report and files](PRACTICE-EXPIRED-SETUP-RECOVERY.md).

## Short target offset fixed; rejected attempt resolved - October 5, 2026 HST

The user supplied the exact provider rejection: short take-profit ticks must be
negative. The preserved payload used positive ticks. V11 corrects signed targets
in the candidate and shared Practice bracket serializers, preserving all strategy
prices/distances and risk limits. Sanitized structured mutation rejection evidence
is now retained; no automatic mutation retries were added.

Two matching fresh read-only rounds proved the attempted parent rejected with no
fills, positions or working orders and unchanged balance. The new strict
rejected-entry resolver archived the reservation with append-only version-3 proof;
original plan/FINAL/journal/receipts remain byte-identical. Existing v10 proofs
remain valid under their historical serialization. Account carry retains the
prior manual trade's profit and this dispatched attempt: two daily slots used,
one further attempt remains. Rejection is not a filled trade or strategy sample.

913 Python / 45 JS passed; zero failures/errors/skips. Practice subset 232 passed.
macOS untested. Corrected short acceptance/fill needs a future bounded provider
run; no execution was restarted during the fix. Next: normal fresh read-only
team preview, source-hash approval and local console confirmation. Never reuse
the prior manifest or treat the original post-fill ValueError as fixed.
[Detailed report and exact files](PRACTICE-SHORT-TARGET-FIX.md).


## Practice short entry rejected; runner halted - October 5, 2026, 20:59 HST

The restarted team run completed warm-start and 745 account readbacks before a
Channel10 short setup produced one durable Order/place intent. No acknowledgement
was retained; execution halted with ProjectXError. The subsequent read-only
recovery check returned two identical rejected parent orders (status 5), zero
fill volume, no fills, no open position and no working orders. All eight collection
validations passed; four balance observations matched the unchanged starting
balance. The previously reconciled manual trade's profit remains intact.

This is a provider-rejected order attempt, not the earlier post-fill readback
failure and not a zero-order/no-intent run. The existing reservation remains;
neither the zero-order resolver nor the manual filled-trade resolver applies.
No retry, order mutation, permission reset or restart was performed. Exact
provider rejection reason was not retained by the mutation error path. The user
has been asked to read the rejected order's explanation in TopstepX after the
read-only API check ended. Do not infer bracket/sign, entitlement or account-mode
failure from the generic ProjectXError alone.

Next: obtain the exact rejection explanation, apply an evidence-based request
correction and sanitized mutation diagnostics as appropriate, then validate a
separate rejected-order reconciliation before any new approved execution.
Private order identifiers and recovery reports remain local/ignored. Last code
verification remains 905 Python and 45 JS passed; this checkpoint is documentation
only. The dashboard may show the original halt while exposure evidence is newer.


## Cumulative Practice dashboard - October 5, 2026 HST

Default view is now Account overview: recorded execution trades, closed net,
fees, counts, P&L history, activity and candidate scoreboard persist across runs
for the same account. The previously reconciled manual trade appears exactly
once in the ledger/account totals and stays out of automated-strategy ranking.
Current position, market, order permissions and risk metrics retain runner
freshness. Archives remain optional explicit run views. The chart is labeled
cumulative closed-trade net; open P&L remains separate, with no invented price
path for the manually managed period.

905 Python / 45 JS passed, no failures/errors/skips; final focused dashboard
rerun 9 passed. Browser display verified. Refreshed only the read-only dashboard
server; active Practice execution continued, observing at verification. No
trading behavior, broker orders or preserved runtime evidence was changed.
macOS untested. Future launches require normal fresh source-hash approval.
See [implementation report](PRACTICE-CUMULATIVE-DASHBOARD.md) for exact files,
scope and limitations. Original provider readback trigger remains unconfirmed.


## Interrupted Practice trade reconciled - October 05, 2026, 20:07 HST

Fresh read-only recovery completed two matching rounds: parent entry and native
target fully filled, sibling stop terminal/cancelled, no position and no working
orders. All eight collection validations passed and four balance observations
agreed. Full fill, pinned fee/commission and account-balance reconciliation passed.

Applied the tested offline manual-trade resolver. Its append-only local proof
preserves the original plan, FINAL, hash-chain journal and receipts; their byte
hashes were verified unchanged. The original account reservation was archived
unchanged after durable proof. Subsequent retained-evidence validation and
continuous account-path reconstruction passed, carrying the actual net result,
one entry and zero losses into session limits. Private evidence stays ignored.

The user-confirmed manual stop change remains labeled manual_intervention and
excluded from automatic-strategy performance. Target fill does not certify the
halted runner's ongoing management or hold-time behavior. Original readback
trigger remains unconfirmed; diagnostic loss is fixed, strict validation retained.

No broker orders were placed, modified, cancelled or closed by this recovery.
No execution was restarted or re-armed. Before another Practice run: fresh normal
preflights and preview, matching source hashes and local console consent; retain
all existing shared account limits and the reconciled profit/entry counts.
This supersedes the pending-recovery status in the earlier checkpoint below.
Last code verification remains 901 Python / 43 JS passed, no failures/errors/skips;
this follow-up changed documentation and ignored reconciliation evidence only.
macOS was not tested. No new architecture phase started.


## Readback diagnostics and manual-trade reconciliation ready - October 5, 2026 HST

Implemented the user's requested recovery work. Local validation failures now
retain sanitized endpoint/stage/field evidence before the existing halt.
The original ValueError's underlying provider trigger is still unconfirmed;
its response was not retained. Do not claim that a transient broker defect has
been fixed or weaken validation to avoid another halt.

Added a separate offline, same-session manual-trade resolver: two matching flat
readbacks, terminal orders, coherent full fills, pinned fees and exact balance
reconciliation are mandatory. It preserves the failed FINAL/journal/receipts,
archives the reservation only after durable proof, carries actual P&L/counts
into account limits and excludes manual outcomes from strategy performance.
No broker mutation, automatic trade adoption or execution re-arming occurs.

Windows verification: 901 Python and 43 JS passed; 0 failed/errored/skipped.
Practice subset: 220 passed. macOS untested for this change. Exact file list and
validation requirements: [PRACTICE-READBACK-RECOVERY.md](PRACTICE-READBACK-RECOVERY.md).

Fresh recovery launcher is open; awaiting the user's local credential check.
No new report yet, so the real trade remains unresolved and the account reservation
remains in place. Last actual readback confirmed open exposure and the user's
manual stop. Do not reuse that stale observation as current flatness. Next:
inspect the new recovery evidence and reconcile only if the strict checks pass.
No new execution or architecture phase was started. Existing arming hashes are
invalidated by these source changes; new execution requires its normal gates.


## Read-only recovery captured open Practice trade - October 5, 2026, 14:35 HST

The user completed Check-Practice-Recovery. Both sequential rounds confirmed
10 MNQ long, one matching full entry fill, and two working full-quantity sell
exit orders. The stop is the user's manually changed level; target matches the
submitted plan. Shared normalization and order/fill identity checks passed for
all current rows; entry balance debit matched the pinned fees plus commission.
No orders were changed, no reservation released and no automatic management
resumed. This is a timestamped read-only observation, not continuing monitoring
or final reconciliation; later exposure must be checked again.

The original post-entry ValueError did not reproduce. Broker history shows
initial entry/child/fill updates around the failure, so a transient update is
possible, but the failed response was not retained and the exact field/root
cause remains unknown. Do not claim it fixed or relax validation on this basis.
Next engineering work: sanitized stage/field diagnostics at the readback failure
boundary and evidence-based handling of transient provider updates. Do not
blindly retry mutations or adopt manually widened protection under the old
risk policy. The current trade stays operator-managed in TopstepX; reconcile
its actual close and manual intervention before another automatic entry run.
The zero-order resolver is inapplicable. Runtime recovery evidence remains
ignored; original run records and protection were not modified.


## Practice execution halted after acknowledged entry - October 5, 2026 HST

At 14:28 HST an EMA long observation was rejected because an account readback
was pending. This was a discarded signal, not a permanent candidate disable.
At 14:29 a new EMA long passed, submitted 10 MNQ with native brackets, and was
acknowledged. The next account readback raised ValueError; the runner halted
REVIEW_REQUIRED and retained its account reservation. No automatic management,
retry, timed exit or restart is running. Current broker exposure requires fresh
read-only evidence; the last dashboard position cannot establish flatness.

The user supplied a TopstepX screenshot showing the parent filled and sell stop
and target working. They confirmed manually moving the stop below VWAP. The
manual stop differs from the frozen entry plan and must not be overwritten or
silently treated as strategy performance. Neither acknowledgement nor that
screenshot completes broker fill/fee/account reconciliation.

The user requested reconnect. Added Check-Practice-Recovery.cmd/.command with a
strict read-only transport: two sequential rounds of bounded, sanitized order,
trade and position fields, plus account balance observations. Normalization
failures retain their exact fixed-field validator message and relevant values;
unknown strings/fields and transport exception prose are withheld. No mutation,
reservation release, automatic trade adoption or strategy/risk change occurs.
Reports go to the ignored reports/practice-recovery directory. Original run
artifacts remain intact. The user has been asked to enter credentials locally
in this checker; inspect its report before diagnosing or changing parsers.

Verification: 211 Practice-focused Python tests passed, 0 failed/errored/skipped,
including four new recovery-check tests. macOS and provider recovery results are
pending. Prior full suite was 888 Python / 43 JS. Do not use the zero-order
resolver for this run: it has an actual order attempt and screenshot-confirmed
fill. Further execution remains blocked pending nonzero-trade reconciliation.


## Team execution authorized for local launch - October 5, 2026 HST

The user explicitly requested the Practice execution step after the successful
team preview. Review confirms no account reservation, resolved prior zero-order
failure and unchanged approved limits. Corrected a remaining console-only label
that named the old single candidate: team consent now lists Band short, EMA both,
Channel short, priority/conflict rules and historical bootstrap. No calculation,
risk, order or lifecycle behavior changed. Targeted verification: 9 startup
approval tests and 20 team tests passed; previous full suite remains 888/43.

Prepare the ignored team manifest against the reviewed preview/account baseline,
current exact source hashes and bounded startup expiry, preserving the prior
manifest in a separate local arming audit. The execution launcher still requires
local credentials, fresh matching preflights and APPROVE TEAM console consent.
Launching the console is not evidence that execution or any fill has occurred.
Next: inspect the new execution run's startup, account ownership, signals,
intents, broker fills/protection and final reconciliation. Never infer fills
from order acknowledgements or relax the shared limits to force a trade.


## Practice team and historical startup - October 5, 2026 HST

Implemented v10 within the user's approved Practice scope. Band 2.5R short,
EMA30 both and Channel10 short share one bar/feature store, account limits and
entry owner. Opposing eligible directions skip; otherwise fixed priority is
Band > EMA > Channel. Ownership begins before transport and persists through
uncertain outcomes until existing consecutive flat/order/fill reconciliation.

The new --team launchers request 90 completed historical minutes across a fixed
future-minute seam. Only a contiguous same-trading-day tail is seeded. EMA needs
60 candles; Band/Channel need 16. Historical and buffered catch-up data cannot
enter trades. Actual receipts and historical CSV hashes are retained separately.
Missing history falls back to cold/partial readiness; malformed history halts.
The existing single-candidate process and all its runtime evidence remain intact.

The original v9 run stopped at 14:09 HST on its first eligible Band signal:
17 stop ticks, 42 target ticks. Its old payload validator expected ceil(42.5)=43
although the frozen generator correctly produced floor(42.5)=42. V10 fixes
this mismatch. Verified retained journal: 39,211 receipts, 1,398 broker reads,
one observation, zero entry plans/intents/acknowledgements/trades. The original FINAL remains
review_required. A fresh user-operated read-only check at 14:14 HST passed; the
existing resolver verified unchanged account history/balance and no exposure,
wrote RESOLUTION.json and archived the original reservation bytes unchanged.
The failure is zero_order_reconciled, not relabeled as a successful execution.

The authenticated team read-only preview now PASSED at 14:18 HST: 90 historical
candles seeded, 2,099 receipts (1,271 buffered during startup), 19 account reads,
zero signals/intents/trades, duration completion, reconciled flat and unchanged
balance. Both archived history hashes verified. Offline reconstruction from
those exact candles/receipts yields 91 unique contiguous completed candles,
matching FINAL; all three candidates ready. No handoff gap/duplicate observed.
The read-only desk at http://127.0.0.1:18769 exposes the three candidate rows.

Next: exact local arming and console consent for the bounded team execution;
new team broker fills/protection remain unverified. Do not automatically launch
execution from this read-only success or retune any candidate.
The separate ignored team manifest has been prepared with both approval flags
false and current source hashes. Team execution stays disarmed pending its own
exact source/account/expiry
review and APPROVE TEAM console consent. No competing API/browser session.

Verification: **888 Windows Python tests passed, 0 failed, 0 errored, 0 skipped**;
**43 JavaScript tests passed, 0 failed, 0 skipped**. The observed 17-tick case is
also covered by the targeted regression test. No broker test was launched by
this implementation work. Implementation commit: 1055a22 on codex/practice-strategy-desk; published to
origin, no merge. This follow-up documentation records provider acceptance.

[Implementation, verification and runbook](PRACTICE-TEAM-WARM-START.md).
macOS and the new team execution remain untested. Provider warm-start passed
this bounded active-session check; no broader reliability claim is implied.

## Observed non-price quote parser fix — October 5, 2026 HST

At 12:34:27 HST, the v8 execution stopped with CONNECTION_FAULT / Missing event
timestamp at market_message. Its last diagnostic is a matching-contract/symbol
GatewayQuote with lastUpdated but no timestamp, bestBid, bestAsk, lastPrice or
price. 2,281 trade receipts, 100 account readbacks and four completed candles;
zero signals/intents/trades. Verified FINAL is stopped_early, reconciled flat,
balance unchanged. No failed-run resolution is needed: normal flat shutdown
already released the reservation and preserved its bytes.

V9 ignores matching quote patches containing neither bid nor ask before requiring
a price event timestamp. It never advances price/receipt freshness or creates a
trade from such a patch. Actual side updates and GatewayTrade still require
timestamps; null/invalid prices, identity mismatches and stale values still fail.
Captured diagnostic reconstruction reproduces the old exception and passes the
new parser. The raw full message was not retained; unknown omitted fields are
not inferred. [Report and validation](PRACTICE-METADATA-QUOTE-FIX.md).

This proves this run's parser failure, not the unknown cause of earlier generic
faults. No signal, risk, sizing, bracket or order rules change. No automatic
reconnect, fallback timestamp or mutation retry was added. Next: user-operated
bounded Practice rerun under current reviewed source, same envelope and fresh
preflight/console consent; end-to-end fills/protection remain unverified.

Verification: **860 Windows Python tests passed, 0 failed, 0 errored, 0 skipped**,
including eight new parser regressions. UI unchanged (last JS result 40 passed).
macOS and real-provider v9 continuation remain unverified. All old artifacts and
runtime databases are preserved; local re-arming requires a separate verified
manifest backup and current source/baseline binding before user console consent.


## New-session baseline verified — October 5, 2026, 12:25 HST

User-operated read-only preflight completed at 12:24:58 HST with no issues,
matching dedicated Practice account/contract and two empty order/position reads.
Retained evidence and continuous account history reconcile; current-session
entry/loss counters are zero. The existing calendar permits startup.

The identical previously approved envelope is locally prepared against source
`e2c2cfa` and this new-session baseline, after a byte-verified manifest backup.
Approval expires at 15:25:51 HST today. The next execution still requires fresh
preflight and exact user console consent; v8 rechecks approval/session eligibility
after each setup wait. No new order evidence exists yet. Strategy/risk limits
unchanged; last suite 852 Python passed, UI unchanged (40 JS previously passed).


## Delayed startup blocked; approval revalidation — October 5, 2026 HST

The v7 launcher opened at 03:47 HST but execution began at 11:46 HST, during
the local calendar's closed interval. It immediately requested
SESSION_CLOSED_OR_UNVERIFIED; zero prints/signals/orders/trades were recorded.
FINAL reports NO_VALIDATED_MARKET_SNAPSHOT and review_required. Two readbacks
showed empty exposure and unchanged balance, but this was not a completed test.
The source manifest approval expired at 06:46 HST: v7 validated it before the
interactive wait and failed to recheck after that wait. No order was attempted.

V8 revalidates the unchanged manifest, approval flags, source hashes, expiry and
existing session gate before setup and after credentials, initial preflight,
console consent and final preflight. No strategy, sizing, risk, signal, market
freshness or broker mutation semantics changed. This closes delayed-start
authorization, not the unresolved earlier intermittent feed fault.

Fresh read-only evidence at 11:48 HST reconciled this zero-order failure through
the existing append-only resolver. Original plan/preflight/journal/receipts/FINAL
hashes are unchanged; reservation bytes archived. Manifest separately backed up
and disarmed. The local calendar permits startup from 12:00 HST (22:00 UTC);
provider availability still requires observation. Next step: a fresh read-only
account baseline in that new trading session, then reviewed local arming and
user console consent for the same bounded Practice envelope. Do not reuse the
expired manifest or delete preserved evidence. See [report](PRACTICE-STARTUP-REVALIDATION.md).

Verification: **852 Python tests passed, 0 failed, 0 errored, 0 skipped** on
Windows, including nine new startup regressions. UI unchanged; last JavaScript
result 40 passed. macOS untested. No authenticated execution launched for v8.


## Read-only connection check passed — October 5, 2026, 03:44 HST

User-operated v7 preview on source `370b572` ran the full 20 minutes, recording
141,283 trade receipts, 375 account readbacks and 19 completed minute candles.
Warmup transitioned to observing at 16 candles. No feed faults, coverage resets,
signals, order intents or trades were recorded. Final reason DURATION_LIMIT,
confirmed flat, balance unchanged. Journal/FINAL/receipt hashes and current
source hashes verified. [Detailed result](PRACTICE-CONNECTION-DIAGNOSTICS.md#provider-result).

The earlier intermittent fault did not reproduce; its cause remains unknown.
Do not describe diagnostic persistence as a proven transport fix. No strategy,
risk or execution code changed during this observation. Last suite remains
843 Python / 40 JavaScript passed; macOS untested.

The identical previously approved Practice envelope has been prepared locally
after a byte-verified manifest backup, with a three-hour expiry. A fresh account
preflight and exact user console confirmation remain mandatory before orders.
No order launcher may bypass either gate. Next is the user-operated bounded
Practice run with detailed fault retention; fills/protection remain unverified.


## Connection fault investigation — October 5, 2026 HST

On `codex/practice-strategy-desk`, after `2ed5d92`, v7 adds persistent sanitized
feed diagnostics and corrects misleading completion/warmup display. The second
execution stopped early with CONNECTION_FAULT after 2,304 prints and only two
completed minute bars, before the unchanged 16-bar strategy history requirement.
No signals, intents or trades occurred; final broker reconciliation was flat.
The precise original feed exception was not retained and remains unknown.

[Report and controlled diagnostic](PRACTICE-CONNECTION-DIAGNOSTICS.md). Dashboard
verification shows “Stopped early — connection fault” on the original archive,
without modifying that archive. Next: user-authenticated 20-minute read-only
`Check-Practice-Connection.cmd` capture, then diagnose its specific failure or
verify uninterrupted warmup. This is not yet a proven transport fix or order
certification. Execution manifest is disarmed after a byte-verified backup.

Full Windows suite: **843 passed, 0 failed, 0 errored, 0 skipped**. JavaScript:
**40 passed, 0 failed, 0 skipped**. macOS untested. Strategy, risk, order rules,
transport fault checks and freshness thresholds are unchanged. No automatic
reconnect or order retry was added. Original evidence and databases preserved.


## User-requested Practice restart — October 5, 2026 HST

Following `0468635`, v6 implements [zero-order resolution](PRACTICE-ZERO-ORDER-RECOVERY.md)
for the preserved permission-error run. A fresh user-operated read-only check
at 02:33 HST showed unchanged account balance, two empty position/order reads,
and the same session order/trade identities. It sends no orders.

Recovery records a separate validated proof and archives the reservation rather
than rewriting FINAL or removing the failed run from account history. Only a
finalized zero-order/no-intent failure is eligible; altered/stale/cross-session
evidence and any order attempt stay blocked. The original failed outcome remains
visible. Current source/approval, fresh preflight and user console confirmation
remain required for execution. Trading/risk/order parameters are unchanged.
Full Windows suite: **836 passed, 0 failed, 0 errored, 0 skipped**; independent
review found no blocker. JavaScript unchanged (last result 33 passed); macOS
untested. Resolution was applied to the preserved zero-order run using the fresh
read-only report: original plan/journal/receipts/FINAL hashes were unchanged,
reservation bytes archived, and account net/counters remain zero. No broker
operation was sent by this recovery. The user-authorized next execution still
requires the launcher preflight and explicit local console confirmation.

## Windows checkpoint failure fixed — October 5, 2026 HST

On `codex/practice-strategy-desk`, starting from `1e29cf7`, v5 addresses the
local permission-error halt in the first user-operated candidate execution.
[Diagnosis, tests and recovery procedure](PRACTICE-CHECKPOINT-RECOVERY.md).
The run stopped at 00:39:08 HST after 18,430 receipts, zero signals and zero order
intents. Its last broker snapshot was flat/empty and balance unchanged. The
original `review_required` FINAL and account reservation are preserved.

Reproduced WinError 5 with a real Windows reader preventing atomic replacement
of a temporary status.json. The actual historical locking process is unknown.
Checkpoint writes now use exclusive unique staging and retry only Windows
replacement conflicts, at 10/20/40ms. Writes/fsync, journals and broker mutations
are never retried. Persistent errors retain the previous snapshot, produce
precise sanitized diagnostics, and halt. A separately writable immutable FINAL
can report a persistent status-file failure without falsely marking completion
or releasing the account reservation. Trading behavior/limits remain unchanged.

146 targeted Practice tests passed, including real Windows lock tests.
Full Windows suite: **827 passed, 0 failed, 0 errored, 0 skipped**. Independent review found
no remaining concrete blocker. JavaScript unchanged (last result 33 passed);
macOS untested. Runtime databases and old run artifacts were not modified.

Current local manifest is disarmed after a byte-verified backup; old approvals
are preserved separately. No authenticated run was started for this fix.
**Do not restart or delete the reservation:** the failed execution remains an
account-history blocker until a fresh read-only provider baseline and explicit
append-only resolution establish safe continuation. Do not overwrite its FINAL,
exclude it from the ledger or relabel it successful to bypass that gate.
Next operational work is that reconciliation, then current local approval and
user-operated Practice verification. Multi-contract short fills/protection and
profitability remain unverified. Exact changed files are listed in the report.

## Approved 5–10 MNQ sizing — October 4, 2026 HST

On `codex/practice-strategy-desk`, starting from `1f16a71`, v4 implements the
user's approved $250 maximum planned risk per trade and 5–10 MNQ range. The
$1,000 daily net-loss stop, $1,500 daily objective, three attempts/two losses,
continuous virtual $50K/$2,000 drawdown model and $200 reserve remain in force.
Frozen 0.5 ATR stops and 2.5R targets are unchanged; profit around $500 is a
preference, not a forced target or altered signal. Lower volatility may produce
a smaller target even at ten contracts; insufficient budget for five skips entry.

Sizing includes per-contract fees, execution allowance and one extra rounding
tick for averaged native protection. Readbacks support complete multi-row fills
and fractional-tick weighted order/position averages while actual fill/order
prices stay tick aligned. Both bracket sides must cover the full position;
fees, fill quantities, weighted prices, gross P&L and balance must reconcile.
Legacy smoke parsing retains its default behavior through an explicit opt-in.

Observed partial or conflicting fills halt with native protection and account
reservation retained; automatic partial-fill recovery is not certified. Review
found and fixed a sequential-readback race: newer open-order/trade evidence could
contradict older history and still permit cancellation/closure. Parent, exit and
trade evidence now agree before any mutation permission is enabled. Independent
review confirmed closure; regression tests include partial parent during expiry,
newly filled exit against an older full position, and conflicting trade evidence.

Verification: 135 targeted Practice tests passed; full Windows suite: **816
passed, 0 failed, 0 errored, 0 skipped**. JavaScript is unchanged (last result 33 passed).
macOS and real-provider multi-contract short protection remain untested.
No credentials were used, no orders sent, no runtime databases changed, and all
old forward/Practice records remain intact. Production strategy/risk/order logic
is unchanged; this version changes only the separately approved experiment.
The ignored local manifest was updated after a separate byte-verified backup.
Current policy/source hashes are recorded; both approvals remain false and
baseline approval/expiry remain unset. No arming or execution launcher was run.

Changed files: `AGENTS.md`; `pilot/practice_policy.py`, `practice_candidate.py`,
`practice_candidate_client.py`, `practice_readback.py`, `practice_smoke.py`,
`practice_smoke_readback.py`; `tests/test_practice_candidate.py`, new
`tests/test_practice_quantity.py`; this handoff, `CURRENT_ARCHITECTURE.md`,
`MIGRATION_ROADMAP.md`, and `PRACTICE-CANDIDATE-EXPERIMENT.md`. Python paths are
under `MNQ-Pilot/`. The report contains the exact limits and sizing examples.

Next operational step: review and locally arm the current 5–10 MNQ envelope
against the verified dedicated Practice account/baseline and final source hashes,
with <=24-hour expiry and the new `FIVE TO TEN MNQ` console confirmation. Never
reuse the superseded one-contract approval. The successful v2 preview continues
to establish feed/readback timing, not multi-contract bracket certification.
Keep the account exclusive and inspect any uncertain/partial outcome locally;
do not delete reservations, resend orders or assume the dashboard confirms flat.

## User-approved daily loss budget amendment — October 4, 2026 HST

The user explicitly changes the isolated Practice daily stop from $300 to
$1,000. `practice-candidate-v3` versions this single policy change. It remains
session-start net loss including marked open exposure and costs, not a new
intraday peak-to-trough trail. One MNQ, $100 planned trade risk, three entries /
two losses, $2,000 overall virtual drawdown and $200 reserve remain unchanged.
Other limits normally stop this initial experiment before the $1,000 ceiling.
No strategy, production risk path or funded/Combine account permission changed.

The disarmed local manifest was updated after a byte-verified separate backup;
prior run plans/finals/reviews remain immutable. Source hashes are refreshed,
approval remains false and no order launcher was started. This amendment
supersedes the $300 amount in the earlier pending approval question; the exact
order-test arming step remains separate. Corrected readback timing evidence from
v2 remains preserved; v3 changes no feed/readback scheduling. Risk regression
tests cover the new threshold, open marked loss, reserve and entry/loss counts.
Full Windows suite: **795 passed, 0 failed, 0 errored, 0 skipped**. JavaScript
unchanged; latest JS result remains 33 passed. macOS untested.

This historical v3 envelope is superseded by the explicit $250/5–10 MNQ v4
approval and implementation above. Its immutable runtime evidence is retained.

## Corrected provider preview passed — October 4, 2026, 23:30 HST

User-operated preview `practice-run-20261005T092940Z-81be7153` used `dd32ad4`.
Verified intact plan/journal/final/raw-receipt hashes and matching current source.
It completed normally: 286 prints, 19 readbacks, zero coverage resets and zero
mutation intents. Final account evidence was flat, with no working orders or
balance change. Local processing delay median 0.020342s / maximum 0.051015s,
versus the prior maximum 2.081948s. Full readbacks still took 2.062–2.187s,
confirming the fix removed consumer blocking rather than loosening freshness.
Provider receipt delay maximum 0.608589s. Baseline is unchanged from the reviewed
preview; the prior smoke-test session-history warning remains documented.

**Read-only connectivity/timing gate passed. No new order certification yet.**
The original manifest remains disarmed with prior-review approval unset. Next
step is explicit approval of the documented one-MNQ short envelope and a new
short-lived local arming record bound to this preview's fingerprint/source hashes,
then user-operated execution launcher and console confirmation. No automatic
launch, credential handling, scaling, funded activation or parameter changes.
Keep both previews and all prior evidence. Test counts remain 793 Python / 33 JS;
no code changed during this provider-evidence review. macOS remains untested.

## Readback scheduling and preview display corrected — October 4, 2026 HST

Implemented on `codex/practice-strategy-desk`, starting from `dafa076`.
Experimental runner version `practice-candidate-v2` moves full account/history
readbacks into a single read-only worker. The main thread continuously consumes
market receipts and remains the only owner of signals, risk, journal and order
state. Worker requests/results are bounded to one outstanding batch, results
are consumed once, and errors/late results halt. Shutdown cancels between
endpoints, joins the worker, and latches mutation denial before credential cleanup.

Entry authorization now uses the last reconciled complete snapshot, no more
than two seconds old at HTTP dispatch, rather than starting another synchronous
five-endpoint read at signal time. Any pending/unconsumed readback blocks writes;
after a mutation a new read is required before another entry. The existing
ten-second full-snapshot bound, two-second market freshness, ownership checks,
native protections, account limits and uncertain-order no-retry rules remain.
This is a documented scheduling change in the isolated disarmed experiment;
production/legacy strategy, risk and execution code were not edited.

The dashboard honors hidden empty-chart text, restores warmup/observing when
market validity returns, labels normal completion distinctly, and displays
archived confirmed-flat evidence as "FLAT AT END" with monitoring stopped.
Old FINAL/REVIEW records are unchanged. Current account freshness is separate
from UI/market refresh; stale positions are explicitly last-recorded observations.

Verification: **793 Python + 33 distinct JavaScript tests passed; 0 failed,
0 errored, 0 skipped** on Windows. A mocked 2.15-second readback plus continuously
arriving trades produced no freshness resets; pending/stale reads block entries,
expired/failed results halt, cancellation stops subsequent endpoints, and worker
cleanup is verified. Independent scoped safety review found no concrete blocker.
Updated display verified against the preserved archive. macOS remains untested.

**Next: repeat `MNQ-Pilot/Check-Practice-Candidates.cmd` locally.** Credentials
must be entered by the user. Require matching new source hashes, validated
market/account, fresh readbacks, no local-age resets from readback starvation,
zero mutation intents, unchanged balance and confirmed-flat duration completion.
Retain all failures and do not waive provider/freshness issues. Orders remain
disarmed; local manifest approvals were not changed. After clean provider
evidence, review and obtain the exact bounded order-envelope approval before
arming. No live-readback or order-certification pass is claimed from mocks.

## First candidate preview reviewed — October 4, 2026, 23:12 HST

User completed `practice-run-20261005T091106Z-610e5d43` on code `7021831`.
Offline journal/plan/final/raw-receipt integrity verification passed; recorded
source hashes match checkout. Preview ended normally at the 60-second duration
limit, with 328 recorded prints, 20 account readbacks, zero mutation intents,
zero entries/trades and unchanged balance. Final readbacks were
empty for positions/open orders; `reconciled_flat=true`, `market_verified=true`.
The locally pinned account remained simulated/tradeable; account identity and
contract matched. The preflight session-activity warning's four order IDs and
two trade IDs hash-match the preserved prior smoke test, not new preview orders.

**Connectivity/account preview passed; execution readiness is NOT accepted.**
All 19 warmup resets reproduce from local receipt-to-processing delay exceeding
two seconds (maximum 2.081948s). None were caused by provider age, timestamp
reversal or >10-second event gaps. Provider delay: median 0.496678s, maximum
0.603830s. The runner performs five serial account/history REST calls on its
market-consumer thread; readbacks arrive about every 3.1 seconds including the
one-second polling interval. This blocks trade consumption and exhausts the
freshness budget. Keep the existing freshness guard and manifest disarmed.

Next required work: remove readback-induced market-consumer starvation while
preserving single-owner order state, fresh execution authorization, durable
evidence, cancellation and uncertain-outcome protections. Add delayed-readback
regressions, then repeat the read-only preview before requesting order arming.
This is concurrency/execution-boundary work requiring Astra Medium or higher;
user's selected High is sufficient. No provider calls, code changes, new orders
or permission changes were made during this review. Existing test result remains
784 Python + 32 JS; not rerun for this evidence/documentation-only review.

UI follow-up observed in the supplied screenshot: the empty-chart message is
shown despite 20 zero-equity samples because `.chart-wrap p` overrides `hidden`;
the last phase can retain `waiting_for_market` after a valid quote returns.
Current exposure is correctly unknown after monitoring stops, although the
archive confirms flat at the final readback. Clarify final-vs-current wording.
Preserve the full run and original FINAL/REVIEW documents unchanged.

## Practice strategy desk and run learning — October 4, 2026 HST / October 5 UTC

Branch `codex/practice-strategy-desk`, based on clean `adb6566`. Implementation
and feature publication authorized; user selected Astra High. This checkpoint
adds the [bounded experiment and runbook](PRACTICE-CANDIDATE-EXPERIMENT.md).
Use the commit containing this section as the code checkpoint; the commit hash
cannot be embedded in its own contents. No merge, authenticated run or new broker
order occurred during implementation. Trading defaults remain disarmed.

Latest retained forward status: October 4 22:17 HST, 320,230 prints, 25 closed
paper trades and zero open at that saved snapshot. Collector is no longer running
and no final artifact exists; retain it as interrupted, not accepted. Band2.5R
short is selected for the first bounded execution experiment (+$95.50 / 3 forward
trades, +$414.50 over twelve historical RTH sessions); band2R stays the paper
comparator. EMA30 led this forward session but lost historically. Exposed, small,
correlated samples do not establish edge or a 2–3-day Combine pass probability.

Implemented a separate one-owner Practice runner, fixed one-MNQ short policy,
one-shot native-bracket transport, continuous virtual $50K path with daily
counters, $2K EOD trailing floor, $3K objective and stricter personal 50%/$1.5K
daily policy. Initial bounds: three attempts / two losses per day, $100 planned
trade risk, $300 daily stop, $200 floor reserve, 120 minutes, 15-second entry
expiry and ten-minute hold. Later Combine sizing remains unapproved.

All new runs retain raw trade receipts, decisions/rejections, broker reads,
intent-before-send events, reconciled fills/costs and final/review artifacts.
Hash chains and an exclusive account reservation block integrity/uncertainty
resets. Cross-run review retains failed, zero-trade and incomplete outcomes;
learning proposes offline investigations only, with no auto retuning/promotion.
Old smoke/forward archives and databases/backups remain unchanged.

The consolidated read-only workspace is http://127.0.0.1:18769/
(`MNQ-Pilot/View-Practice-Desk.cmd`). It shows Practice account/market/exposure,
P&L, native protection, equity, candidate rankings, trade/order evidence and
archived reviews. Method text is collapsed; unknown/stale states stay visible.
Practice fields remain unknown until authenticated preview; retained paper data
is explicitly stale. Mobile uses the user's remote PC connection, not a public
or LAN endpoint. Desktop/narrow viewport checked; macOS remains untested.

Final local verification: **784 Python + 32 distinct JavaScript tests passed;
0 failed, 0 errored, 0 skipped.** Independent safety review's three blockers
(historical working sibling, fee-schedule mismatch, duplicate-launch directory)
were fixed with regressions and rechecked. No changes to existing production
signals, strategy/risk settings, legacy order paths or runtime schemas.

**Next operator step:** close competing Topstep browser/API sessions, open
`MNQ-Pilot/Check-Practice-Candidates.cmd`, enter credentials locally and let the
60-second read-only preview finish. It cannot submit/cancel/modify/close orders.
Review account/contract, exact market freshness, prior evidence, baseline
fingerprint and matching code/config hashes. Then obtain the exact envelope
approval and <=24-hour local manifest arming before the execution launcher.
Local confirmation is also required at launch. Do not delete reservations or
retry an uncertain order. Prior long-smoke commission mapping now has dated
support ($0.36 API fee + $0.25 commission per side); original REVIEW_REQUIRED
artifact is preserved. Its old generic market-fault subtype is still unknown.
Short fill/native protection and new authenticated UI remain provider-unverified.
Next execution certification needs Astra Medium or higher for broker/state
review; the user's High selection is sufficient. Stop before further scaling.

## Forward heatmap connected — October 4, 2026 HST

[Dashboard report](FORWARD-DASHBOARD.md): master desk now has eighteen selectable
candidate tiles, green/red net marked paper P&L, positions/parameters/decisions
and recent simulated closes. Five-second UI polling reads thirty-second collector
snapshots; stale/censored evidence is explicit and separate from recorded frames.
Read-only viewer: http://127.0.0.1:18768/ (`View-Forward-Paper.cmd`), with separate
ignored UI state and all POST actions denied. Normal dashboard also gains panel
after its next restart. No collector, strategy, risk or execution change.

Found earlier run `forward-paper-20261005T013644Z-f36ed1c5` interrupted: no process,
no final report; preserve all artifacts. User locally authenticated a fresh run
`forward-paper-20261005T014900Z-83943f50`; verified eighteen candidates and 123 fresh
prints via API/UI, with no positions/trades at that check. Collector must remain
open; prior interruption cause unknown. Do not treat this as forward acceptance.
749 Python + 20 distinct JavaScript tests passed, zero failures/errors/skips.
Narrow viewport and candidate inspector checked visually; macOS untested.

## Start-now extended-session paper testing — October 4, 2026 HST

The user explicitly removed the NY-only restriction for this paper experiment.
Both forward launchers now pass `--session all`; the CLI retains explicit NY
baseline mode. Version v2 pins/replays the mode. Existing all-hours paper preset
opens rolling candidates after observed warmup, retaining account risk limits,
blackouts and conservative maintenance cutoff. Source remains
`forward_research_paper`, so all mode does not enable independent trials.
Opening-range hypotheses still require their NY opening window; VWAP uses the
existing 18:00 NY all-session anchor and remains unavailable when it was missed.
No backfill or forced trades. Separate extended outcomes from NY baseline.
No broker orders, production settings or frozen candidate parameters changed.
Local login is still required to start receiving real data.
Extended-mode verification: **744 passed, 0 failed, 0 errored, 0 skipped** on
Windows. Sixteen forward tests include evening paper fills, retained daily
account gates, missing VWAP anchor, maintenance/blackouts and extended-mode
capture/replay. macOS not run. No authenticated performance is claimed yet.

## Forward paper implementation — October 4, 2026 HST

User approved moving to live-data simulated forward testing. Feature branch:
`codex/forward-paper-testing`, based on clean `ec813bf`.
[Runbook and limits](FORWARD-PAPER-TESTING.md) describes the separate launcher,
all eighteen frozen candidates and frozen historical-evaluation settings.
New market-only collector, single-consumer research state and matching replay
reuse existing calculations/paper mechanics. No production strategy, risk, order,
runtime DB or dashboard changes. All real orders remain disabled in this path.
No authenticated forward run has been performed yet; local credentials and an
uninterrupted NY session are the next operational dependency. Start before
09:30 NY for full opening/VWAP coverage; no historical warm-start is implied.
Keep the computer awake and close competing Topstep browser/API sessions.
Use `MNQ-Pilot/Start-Forward-Paper.cmd`; the console/status file are the current
viewing path, not the synthetic desk preview. Each new run has separate accounts;
never combine their P&L as one continuous prop account path. The prior twenty
session/thirty trade support floor is not a claim of statistical sufficiency.
Final Windows suite: **742 passed, 0 failed, 0 errored, 0 skipped**, including
fourteen new forward tests and nonempty economic replay. macOS not run for this
phase. Publish this feature branch only; no merge or runtime artifacts.

The preceding bounded Practice run really filled/closed one MNQ, observed the
correct signed native bracket, and ended with five empty exposure readbacks.
It remains REVIEW_REQUIRED: the market-validity trigger is unresolved; the user
attributes a $0.50 balance discrepancy to commissions, without a verified API
fee mapping yet. Its journal and prior rejected attempt remain preserved.
Local Practice manifest approval was disabled again; do not rerun or reset it
as part of this paper research. No new Practice attempt is authorized here.

## Identified Topstep history and frozen-candidate check — October 4, 2026 HST

Resumed the user-authorized read-only acquisition after local masked login.
From clean `bc9214c`, results branch `codex/identified-history-validation`.
[Full report](IDENTIFIED-HISTORY-VALIDATION.md) contains all eighteen outcomes,
dataset hash, precise scope, exclusions and limitations.

Downloaded 45,652 one-minute bars for MNQZ6 / `CON.F.US.MNQ.Z26`, August 6 through
October 2 UTC, from an 89-day request. The older active-contract data are sparse;
this is not 89 complete front-month sessions. Provider identity and input/source
hashes verified. No stitching, tick conversion or invented missing bars.
Primary coverage audit retained 12 complete calendar-verified RTH sessions /
4,632 bars, September 16–October 2. September 18 remained excluded for unverified
expiry scheduling. Selection and all candidate IDs were frozen before P&L.

All 18 candidates completed baseline plus higher-slippage runs, zero failed or
censored. Eleven were positive at baseline, seven at both costs. Three short-only
band-reversion variants returned $318.50/$448/$414.50 baseline and
$203.50/$234.50/$257.50 under higher slippage. Only 18 baseline trades each;
they had lost money in the earlier three-day comparison. The previously promising
EMA10/20 long-only candidate lost $369 here. No candidate is accepted/promoted,
and none recorded five $150+ winning days. No prop-firm simulation is claimed.

Preserve `reports/identified-history-20261005T002509Z/` and its
`frozen-candidate-evaluation/` subdirectory, plus both local helper scripts.
Earlier paused-acquisition and search artifacts are unchanged. Credentials stayed
in memory; acquisition exited. Runtime DBs, backups, live strategy/risk/order
behavior and configuration were unchanged. Only report/handoff/roadmap are tracked
for this results checkpoint; no raw data, merge or broker orders.

Targeted Windows verification: 48 passed, zero failed/errored/skipped. Application
source is unchanged from the previous 728-pass full suite; macOS not run here.
Next: acquire broader liquid contract history with explicit roll handling and
predeclare further evaluation, preserving the contradictory evidence. Do not
retune on these twelve sessions. Dated Topstep account modeling and Practice
certification remain separate. Astra Medium is recommended for that next work.

## Offline strategy-family search completed — October 3, 2026 HST

User explicitly approved testing new strategies and thousands of parameters.
From clean `6dcc1b3`, branch `codex/strategy-research-search` adds six offline
families through a standalone CLI; production dispatch, settings, risk/order
behavior and runtime databases remain unchanged. [Research report](STRATEGY-SEARCH.md)
records literature sources, exact rules, selection policy, results and changed files.

Completed 3,456 configurations: 0 failed, 367 censored at gaps with open exposure,
3,089 scoreable; 867 development-positive. The 18 development-frozen candidates
received later-date and actual higher-slippage checks; four were positive later,
including two channel variants with identical outcomes. The leading EMA10/20
long-only candidate made $180.50 / 8 development trades and $196 / 8 later trades,
falling to $70 / 6 under higher slippage. No model is promotion-eligible.

These remain exploratory results on unknown-contract, previously exposed legacy
OHLC. Four training days and three later days are not a scientific holdout or
prop-firm simulation. Do not cherry-pick them into an accepted strategy. No neural
network or autonomous production learning has been activated. Preserve all raw
private artifacts in `reports/strategy-search-20261003/` (about 0.4 GB), including
plan, ledger, per-trial observations/fills, frozen shortlist and stress results.
Source input and module hashes matched the frozen plan after completion.

Full Windows suite: **728 passed / 0 failed / 0 errored / 0 skipped**. macOS not
run for this phase. Existing live/trading source files unchanged; only new offline
research modules/CLI/tests plus documentation. Publish on the feature branch only,
with no merge and no raw-data publication.

Next: acquire verified, contract-identified history, freeze larger chronological
evaluation boundaries, and retest these candidates before further parameter search.
TradingView MCP's first tool read still needs a fresh session. Dated Topstep $50K
Combine/Express Funded account modeling and Practice certification remain separate
unfinished gates. Astra Medium is recommended for the next data/evaluation design.

## Backtesting started — October 3, 2026 HST

User authorized starting backtesting. From clean `327df6f`, created
`codex/first-backtest-baseline` and ran the three unchanged existing scalp models
on 7,109 legacy candles across seven selected September NY calendar dates.
[Baseline report](FIRST-BACKTEST-BASELINE.md) records the frozen plan, hashes,
results and limitations. EMA: 12 trades / -$46.50; breakout: 6 / -$15.00;
reclaim: 9 / -$223.00. No model produced a $150+ net winning day.

This is a provisional development benchmark only: contract/provider identity is
unknown, coverage is incomplete, earlier adaptive use prevents claiming a pristine
holdout, and these independent runs are not a portfolio or prop-firm simulation.
No tuning or strategy promotion. Raw artifacts remain ignored under
`reports/first-baseline-20261004T014200Z/`; preserve them locally. Targeted Windows
tests: 37 passed, zero failed/errored/skipped. macOS not run for this checkpoint.
Application/configuration, trading/risk/order behavior and runtime databases are
unchanged. Only the report, handoff and roadmap are committed; no merge or orders.

Next data gate: obtain contract-identified history and establish coverage plus
chronological research splits. TradingView MCP tools remain unavailable in this
running chat despite prior local OAuth; verify actual read capabilities in a
fresh Codex session. Then freeze dated $50K Combine/Express Funded Standard rules
and implement the separate account-path evaluation before claiming pass/payout
results. Astra Medium is recommended for that methodology and data-integrity work.

## TradingView integration — October 3, 2026 HST

User approved official MCP setup plus interactive agent-linked charts, starting
from `dc8b93d` on `codex/tradingview-research-charts`. See
[implementation report](TRADINGVIEW-INTEGRATION.md) for scope, files and limits.
Local TradingView OAuth succeeded; endpoint and research/read tool allowlist were
verified. This running chat did not reload the tools: a fresh Codex session must
perform the first bounded symbol/bar read before claiming MCP data validation.
Credentials/configuration are local and outside Git. M7 remains unactivated.

Master desk now renders selected-source candles and volume with locally vendored
TradingView Lightweight Charts 5.2.1, pan/zoom/crosshair, fit/latest controls and
candle-to-agent evidence selection. Archive isolation and shadow labels remain.
Windows: 717 Python + 18 JS passed, no failures/errors/skips. Synthetic desktop
and 390px phone checks passed. Remote CI/macOS GUI are not yet verified here.
Trading/risk/order/research calculations and existing runtime databases unchanged.

Confirmed research target: Topstep $50K Trading Combine → Express Funded Standard,
five non-consecutive $150+ net winning days per payout cycle. Full dated payout
and account rules must be frozen before research modeling. No prop simulation or
broker activation is included in this chart checkpoint. Recommended next work:
finish the MCP read check, then the separately scoped M6-based prop-firm research
baseline. Astra Medium is recommended for that research/account methodology.
Isolated synthetic preview: http://127.0.0.1:18767/ (not phone-accessible localhost).

## Animated neuron field — October 3, 2026 HST

User-requested visual refinement implemented on `codex/visual-neuron-field`,
from clean checkpoint `8e59afc`. [Report](VISUAL-NEURON-FIELD.md) records the
322-point colorful field, attributed/playback pulses, motion controls, file list
and limits. Windows: 717 Python + 11 JS passed, zero failed/errored/skipped.
Synthetic desktop/390px QA passed. Remote CI and macOS GUI remain unverified for
this refinement. No trading/research method, broker/model/source activation or
runtime data changes; server change is only the new static script route.
The loopback synthetic preview at http://127.0.0.1:18766 uses
`reports/phase3-qa/preview.py`; entries/adaptive research are disabled. It may be
left open for user inspection; stop only that preview when no longer needed.
The user's explanation of large strategy search is recorded as context, not an
implemented or accepted capability. Phases 4–6 remain outside this task.


## Visual command center refresh — October 3, 2026 HST

User-requested visual follow-up to completed Visual Desk phases 1–3, on
`codex/visual-desk-command-center` from `72111be`. Compact color-coded topology,
central Supervisor, clickable readiness history, recorded journal event chart and
candle volume are implemented. [Report](VISUAL-COMMAND-CENTER.md) lists files,
boundaries and verification: 716 Python + 7 JS passed, zero failed/errored/skipped;
synthetic desktop/phone browser checks passed. Backend/trading behavior unchanged;
no provider, model, broker activation or runtime migration. Existing databases and
backups preserved. Phase 4–6 remain unapproved. Model/source setup and bounded real
service validation remain the next separately approved integration work.


## Visual Trading Desk Phase 3 complete within offline scope - October 2, 2026 HST

Checkpoint prepared at 2026-10-02T17:39:28-10:00. Branch
`codex/visual-desk-phase3`, from the clean synchronized Phase 2 checkpoint
`36e7b125b3c361bcd715087e6aa6ceff3bf51612`. Implementation and local offline
acceptance are complete: **715 Python tests + 4 JavaScript tests passed**,
zero failed/errored/skipped. Implementation commit `94255db4a4d8eafcb6f2d7423b00f47aa124a976`
is published to private `origin` with matching remote SHA and upstream tracking.
All four Windows/macOS Python 3.11/3.12 CI jobs passed **715 Python + 4 JavaScript
tests each**, zero failures/errors/skips ([CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/37093638401)).
This docs-only closeout checkpoint follows that implementation commit. Final local/
remote synchronization and clean working tree are verified after publication.
No merge occurred.

[Phase 3 report and operator guide](VISUAL-DESK-PHASE3.md) records the complete
scope, changed files, resource bounds and limitations. M7 now owns an explicitly
started standalone research/news process and separate ignored evidence store.
Persistent budgets/claims, timeout/restart locks, registry-frozen inputs, typed
attributed output and human-selected M6 proposal registration are implemented.
The master desk reads current jobs/news/proposals without starting any service;
archived trading frames remain separate from current research context.

**News/model services remain disabled and unactivated.** No feed/provider or
model was selected by the user during implementation. Tests use synthetic evidence
and fake transports. Local Ollama is an optional adapter, not an installed,
verified or running service. Real source availability, semantic quality and
locally pinned model setup remain explicit integration gates. No external paid
service or disclosure of private trading records is authorized by this closeout.

The existing adaptive loop, M6 evaluator and trading/strategy/risk/order behavior
are unchanged. Runtime databases, backups and credentials were untouched. No broker
activation, Practice retry, runtime migration, model installation or live feed call
occurred. Existing Practice fill/native-protection certification remains separate.
Local desktop/phone synthetic browser checks passed. macOS offline behavior is
CI-tested; no macOS GUI or real model/provider validation is claimed.

Stop at Phase 3. Phases 4-6 remain proposals requiring approval. Recommended next
work is explicit local model/source selection and bounded real research-service
validation, followed by separately approved Phase 4 integrated shadow evaluation.
Astra Medium is recommended for live evidence/availability and research integration
review; routine configuration and documentation can use Sol. Preserve all no-trading,
no-self-promotion and untouched-holdout boundaries.

## Visual Trading Desk Phase 2 complete - October 2, 2026 HST

Checkpoint prepared: 2026-10-02T16:21:50-10:00. Branch `codex/visual-desk-phase2`,
from clean Phase 1 checkpoint `f3ac839`. Phase 2 implementation and local
acceptance are complete. Implementation commit `ba4527a4928b819dee8ca33e0505002e4c3af970`
is published to private `origin` with upstream tracking and verified matching SHA.
All four Windows/macOS Python 3.11/3.12 CI jobs passed **678 Python + 1 JavaScript
test each**, zero failures/errors/skips ([CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/37089595756)).
This docs-only closeout commit follows that code commit. Local/remote final state
and clean working tree are verified after publication. No merge occurred.

The new default Master desk shows a central supervisor and clickable specialists,
frame-linked MNQ candles, actual recorded tasks/decisions, bounded archive playback,
readiness and provenance. No trained neural network or news/AI feed is implied.
Existing workspace, journal, risk, backtest and research controls remain available.

The user approved versioned research-only technical directional balance and 1,000
seeded two-session Monte Carlo resamples. Sentiment requires all three ready inputs;
missing/stale is unavailable, never zero. MC requires 30 eligible trades across
20 traded sessions, with separate contracts/models/modes and no proven-alpha,
profit-probability or account-certification claim. Current-ledger analytics are
explicitly separate from historical frame evidence. Full method, file inventory,
resource bounds and acceptance details: [Phase 2 report](VISUAL-DESK-PHASE2.md).

Local Windows: **678 Python tests passed / 0 failed / 0 errored / 0 skipped**;
**1 JavaScript startup test passed**, syntax checks passed. Synthetic desktop/phone
browser QA passed. macOS offline behavior is CI-tested; no new authenticated/live
provider or macOS GUI validation is claimed. Existing runtime databases/backups/credentials were untouched.
Trading/strategy/risk/order and legacy adaptive behavior are unchanged. No broker
activation, Practice retry, runtime migration or merge occurred.

Stop at Phase 2 completion. Next approved phase is Phase 3: supervised AI research
and News/Market Context Agent under the existing visual-desk plan. It has not begun.
Phases 4-6 remain proposals. Practice native-order/fill/protection certification is
still pending independently. Astra Medium is recommended for Phase 3's external
source availability/provenance, research scheduling and no-promotion/no-execution
boundaries; scoped implementation can use Sol. Re-read current architecture and
roadmap before resuming. Preserve all Phase 2 limitations; no auto-promotion.


## Visual Trading Desk Phase 1 complete - October 2, 2026 HST

Branch: `codex/visual-desk-phase1`, from checkpoint `85ad8c1`.
Implementation commit: `ee816ffd89cac6351e945fe39455aed43170b8bf`, published with
matching remote SHA and upstream tracking to private `origin`. No branches merged.
All four Windows/macOS Python 3.11/3.12 jobs passed on that exact implementation
commit: **649 passed each, zero failed/errored/skipped**
([CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/37086818287)). This
docs-only closeout checkpoint follows that code commit. Local/remote final state
is verified after publication; no runtime data is included. Offline macOS is
CI-tested; no new authenticated/live-session result is claimed.
[Implementation report](VISUAL-DESK-PHASE1.md) contains the exact file list,
acceptance evidence and publication/CI status. Local Windows Python 3.12.10:
**649 passed / 0 failed / 0 errored / 0 skipped**. Full 1,347-frame deterministic
replay retains the characterized 140-candidate hash. Source resets, queue loss,
storage failure, bounded shutdown, launcher cleanup and no-lookahead views are
covered; observer errors cannot alter the existing paper input path.

App now captures frozen frames at completed-bar boundaries, then a bounded worker
evaluates existing M3 specialists and M4 shadow arbitration. A separate ignored
hash-chained activity journal persists outputs before publication. The additive
`visual_desk` snapshot preserves original IDs and exposes freshness/availability.
Bootstrap plain Prints without receipt provenance are explicitly skipped.
Synthetic demo events are labeled synthetic; live depth remains unconnected.

Strategy/risk/order rules and legacy adaptive behavior are unchanged. No broker
or external AI call, runtime database migration, real-data recording publication
or Practice retry occurred. Existing Practice evidence and approval gates remain
intact; fill/native-protection certification is still pending.

Stop at this phase boundary. Next approved phase is Phase 2: chart-linked activity
and agent operations UI. Phase 3 includes supervised research plus the requested
News and Market Context Agent. Phases 4-6 remain proposed. Astra Medium is
recommended for Phase 2's replay/time-of-availability and event-to-chart integration
review; scoped UI implementation can use Sol. No next-phase work has begun.

## Visual Trading Desk phases 1-3 approved - October 2, 2026 HST

User approved [the proposed plan](VISUAL-TRADING-DESK-PLAN.md). Phase 1 is in
progress on `codex/visual-desk-phase1`, based on clean checkpoint `85ad8c1`.
Phases 2-3 are approved future work; phases 4-6 remain proposals. Report and stop
at each phase boundary. M7 implementation is now authorized only within phase 3.
No implementation acceptance is implied by this authorization checkpoint.

The user additionally requested ongoing news/current-event scanning and sector/
equity sentiment judgments. Include the News and Market Context Agent in phase 3
under the plan's provenance, bounded scheduling/budget and research-only authority
contract. This is an approved requirement, not an implemented or activated feed.

Existing trading path, risk and execution rules remain authoritative. Practice
certification still lacks real fill/native protection evidence after the signed
stop correction; its ignored journals/backups and local approval state must stay
preserved. This approval does not authorize a new order test or broker activation.
The most recent verified suite remains 637 passed, zero failed/errored/skipped;
new phase tests/results will be recorded separately at completion.

## Broker stop-offset correction - September 30, 2026 HST

The user supplied the rejected order's provider reason: "Invalid stop loss ticks
(40). Ticks should be less than zero when longing." This identifies a signed
stop-offset serialization defect in the diagnostic and the shared ProjectX
bracket adapter. It does not indicate an account, feed or strategy-signal defect.

The diagnostic long bracket now sends stopLossBracket.ticks=-40 and
 takeProfitBracket.ticks=+40. Shared ProjectX.bracket serializes the stop as
-side * absolute_stop_ticks: negative below a long entry, positive above a short
entry. Existing geometry validation still uses positive distances. Target offsets
are unchanged; no claim of live short-side or target certification is made.
The official order-place reference describes integer ticks without specifying the
long-stop sign; the reported broker rejection is the direct evidence for this fix:
https://gateway.docs.projectx.com/docs/api-reference/order/order-place/

Files changed: MNQ-Pilot/pilot/practice_smoke.py, MNQ-Pilot/pilot/projectx.py,
MNQ-Pilot/tests/test_practice_smoke.py, MNQ-Pilot/tests/test_core.py,
docs/SESSION-HANDOFF.md and docs/PRACTICE-SINGLE-ORDER-TEST.md. Tests cover the
correct long distance/sign, rejection of the old positive diagnostic stop before
transport, and unchanged short-stop direction. The old test expectation encoded
the faulty unsigned long stop and has been corrected.

Order payload serialization changed; intended stop/target prices, strategy, risk
limits, position sizing and autonomous activation did not. No broker call or retry
was made. Local approval remains false and the rejected-order journal is preserved
in place. The existing current-session activity check and persistent reservation
continue to block another test; do not clear these simply to retry. Real fill and
native-protection certification remain pending. Full local Windows Python 3.12.10 suite: 637 passed / 0 failed / 0 errored /
0 skipped. All four Windows/macOS Python 3.11/3.12 CI jobs also passed 637 tests
on correction commit 16bb1ea:
https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36806897100

## Order attempt rejected - September 30, 2026, 16:35-16:36 HST

The user-run test returned REVIEW_REQUIRED. Its preserved journal records one
Order/place mutation intent, then a ProjectXError; no mutation acknowledgement.
Three halt readbacks show the matching custom-tagged parent with broker status 5
(rejected), fillVolume=0 and filledPrice=null. All show zero trades, positions and
open orders; balance stayed at the preflight value. This confirms a rejected,
unfilled order and repeated flat observations for that attempt, not certification.
No cancellation, closure, duplicate entry or automatic retry occurred.

The exact broker rejection reason was not retained: the current diagnostic saves
exception type only, and history normalization lacks a rejection-reason field.
Do not assume the cause was bracket mode, risk settings, price or API entitlement.
The user has been asked to inspect the rejected order's reason in TopstepX after
the API test ended. Exact account/order identity remains in local ignored evidence.
The journal must stay in place. Local approved=false was restored and the prior
manifest preserved. Do not archive/reset the submitted-attempt reservation or
retry until the cause is reviewed and another test is explicitly authorized.
No code changes, strategy changes or runtime DB changes. Existing offline result
is 634 tests passed locally and all four Windows/macOS CI jobs. Phase NOT CERTIFIED.

## Partial-quote live preview verified - September 30, 2026, 16:33 HST

The ignored smoke-preview-9e36d9049a494936b9506590796cc90c.json report passed for
the pinned Practice account and MNQZ6. Bid and ask carried different event and
receipt times; the older side was approximately 0.336 seconds old at capture.
Both sides and the real trade satisfied freshness and spread checks. This is
observed partial-update compatibility, not order/fill certification.

The prior blocked journal was audited: exactly one reserved event, no mutation
intent or acknowledgement. Its bytes matched the recorded SHA-256. It was renamed
to a unique ignored smoke-presend-reservation archive and verified byte-for-byte;
no evidence was deleted. A local review record preserves the archive and hash.
The unchanged user-approved envelope was restored to approved=true for another
user-controlled launch. No broker call was made during preparation. This is not
an automatic retry of a submitted/uncertain order: the prior run never dispatched.

Next: user runs Test-Practice-Single-Order.cmd with local credentials and the same
exact confirmation phrase. Inspect its result before any further attempt. One
MNQ buy limit, 40-tick native stop/target, 15-second entry expiry, 30-second holding
target; no widening, autonomous entries or mutation retry. Existing 634-test local
and four-platform CI results remain current; this checkpoint changes docs only.

## Partial quote fix - September 30, 2026 HST

The approved order attempt stopped during market quote/trade startup, before any
mutation intent. Its preserved account journal contains only the reserved event.
The saved blocked report shows an ask-only GatewayQuote patch: bestAsk present,
bestBid absent. The diagnostic incorrectly treated every quote as a full bid/ask
snapshot, causing Invalid MNQ price. No broker order was sent by that attempt.

The diagnostic now accumulates bid and ask independently within the single
acknowledged connection. Missing fields retain their previous values AND original
provider/receipt timestamps; unrelated quote fields refresh neither side. Both
sides and an actual trade must still satisfy the two-second freshness bound.
Explicit null/zero/off-tick values, per-side timestamp regression, future data,
wrong identity, crossed/wide markets and feed faults still prevent entry. Updates
are validated before either side changes. Evidence includes separate side times;
aggregate quote timestamps conservatively reflect the older side.

Five new regression tests cover the observed partial startup and stale/invalid
cases. Full local Windows Python 3.12.10 suite: 634 passed / 0 failed / 0 errored /
0 skipped. All four Windows/macOS Python 3.11/3.12 CI jobs passed 634 tests each on
`2e3ca10`, with zero failures/errors/skips:
https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36805960666 No strategy, risk, order or production-feed
code changed. Files changed: MNQ-Pilot/pilot/practice_smoke_feed.py,
MNQ-Pilot/tests/test_practice_smoke.py, docs/SESSION-HANDOFF.md and
 docs/PRACTICE-SINGLE-ORDER-TEST.md.

The user-approved envelope is unchanged, but the local manifest has been set to
approved=false during verification (prior manifest separately preserved). The
reserved journal is untouched and continues to block the Test launcher. A new
read-only Check preview is requested. After successful verification, reconcile
and preserve/archive the proven pre-send reservation before preparing another
user-controlled attempt; do not silently delete it or reset uncertain outcomes.
No authenticated order test or certification is claimed.

## Bounded order test approved - September 30, 2026 HST

The user explicitly approved the concrete single-order envelope: the pinned
Practice account, MNQZ6, buy one at a fresh-ask limit, native 40-tick stop and
40-tick target, 15-second entry expiry and 30-second holding target, no retries.
Fees/slippage and uncertain-response limitations were included in the approval.
The ignored local manifest is now approved=true; a separate local approval record
preserves the prior manifest and exact scope. No test reservation existed at
activation. No launcher was started or authenticated broker mutation made by the
assistant. Autonomous strategy execution remains disabled.

Next: user opens Test-Practice-Single-Order.cmd, enters credentials locally, and
confirms the exact console phrase. Keep the Practice account exclusive and Auto
OCO mode enabled; do not use the legacy autonomous Practice launcher. Inspect the
resulting persistent journal before any second test. Never delete/reset a journal
to bypass an uncertain outcome. Live test/fill/protection evidence remains pending.
Code remains 02b97de with 629 tests passing locally and all four offline CI jobs.

## Real-provider price preview PASS - September 30, 2026, 16:08 HST

Inspected local ignored report smoke-preview-4f370459a6ad4010aed75c63d34e8862.json:
READ_ONLY_PREVIEW_PASS for the pinned dedicated Practice account and MNQZ6.
Bid/ask spread was two ticks; last trade was inside the spread. Provider quote
and trade observations were about 0.19 seconds old at report capture, with
approximately 0.157-second receipt delay. These are internally consistent API
observations, not independent cross-feed price verification or a fill test.
The fresh account/contract/calendar checks completed on this preview path.

Local manifest remains approved=false; report order_permission=false and
certified=false. No smoke account journal exists and no order was attempted.
The earlier local_manifest stops correspond to the unapproved execution path;
the read-only launcher succeeded. The first earlier quote/trade failure remains
unexplained because that run lacked detailed diagnostics; this successful run
demonstrates current connectivity, not proof that intermittent failures are fixed.
Next gate is explicit approval of the documented one-contract / 40-tick native
stop and target / 15-second entry expiry / 30-second hold-target envelope before
arming the isolated Test launcher. Never substitute the saved platform preset.

## Verified offline publication

Implementation commit `02b97dee68e77752559dcb1a5732c3ffddcf5b0e` is published on
`origin/codex/practice-certification` in the verified private repository.
All four Windows/macOS Python 3.11/3.12 CI jobs passed 629 tests each, with zero
failures/errors/skips: https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36804059759
Local Windows results match. This confirms offline portability only, not real
macOS broker access or actual order certification. No merge or runtime-data push.
The repeat read-only price preview remains pending; local approval is still false.

## Isolated order diagnostic implementation - September 30, 2026 HST

Auto OCO Brackets is confirmed by the user's screenshot. The dedicated
single-order diagnostic is implemented separately from autonomous strategy
execution; [usage, envelope and limitations](PRACTICE-SINGLE-ORDER-TEST.md).
The local pinned manifest remains approved=false. No authenticated order call,
Practice runner activation, production-rule change, DB migration or backup change.
The user has been asked to run Check-Practice-Single-Order.cmd for a read-only
quote/trade preview while offline verification finishes. Actual submission still
requires approval of the exact one-contract / 40-tick stop/target envelope, then
local console consent. Do not silently widen to the platform's saved $500/$1000
preset. Do not launch Test-Practice-Single-Order.cmd yet.

The reservation journal persists across success/failure and refuses every restart;
never delete it to retry an uncertain test. Ambiguous outcomes retain native
protection and stop mutations; Ctrl+C is not guaranteed flatten. Native child
association uses exclusive-account shape/price evidence and is labeled inferred.
Generic broker authorization and the M5 strategy adapter are unchanged. No M7.
Local Windows Python 3.12.10 offline suite: 629 passed / 0 failed / 0 errored /
0 skipped, including 41 new diagnostic tests. The user's first read-only price
preview stopped at market_quote_and_trade with ValueError before order permission.
Sanitized feed diagnostics were added and a repeat preview is requested; do not
claim provider quote compatibility or proceed to order approval until inspected.
All four Windows/macOS Python 3.11/3.12 CI jobs passed the same 629 tests on
02b97de (run 36804059759). No authenticated order requests occurred.

## Single-order test preparation - September 30, 2026 HST

User confirmed Astra Medium and authorized preparing a controlled Practice order
test. [Concrete proposed envelope](PRACTICE-SINGLE-ORDER-TEST.md): exact locally
verified account, MNQZ6, one buy limit at fresh ask, 40-tick native stop/target,
15-second entry expiry and 30-second holding target, no retries. Actual writes
await approval of that envelope and a tested isolated diagnostic runner.
The existing autonomous Practice launcher is unsuitable and remains unstarted.
Provider documentation identifies Auto OCO Brackets as a prerequisite; user
confirmation is pending. Do not remove protection to bypass Position Brackets
rejection. No code, strategy/risk/order rules, runtime databases or backups changed.
The previous preflight PASS remains valid as historical bounded read-only evidence,
not order certification. Next work is this minimal test path, not full autonomous
activation. M7 remains out of scope. Current code test result remains 588 local
passes with zero failures/errors/skips; no new tests run for this docs-only change.

## Read-only provider PASS - September 30, 2026, 15:38 HST

The local report preflight-20261001-013821-989db4bd.json records
READ_ONLY_PREFLIGHT_PASS in 3.785 seconds for the user-selected dedicated
Practice account and active MNQZ6 contract (tick size 0.25, tick value 0.50).
The account was simulated/tradeable with a stable balance. Both open-order and
position reads were empty; current-session order/trade history was empty.
No issues were reported. Exact account identity and balance remain in the ignored
local report; no credentials or runtime evidence are published.

This completes the initial bounded read-only provider check only. Order permission
remains false, certified remains false, and account_snapshot_complete remains
false. Empty responses do not validate nonempty fill/protection schemas or prove
history completeness. No broker orders, runtime DB changes or backup changes.

Next: normalized order/fill/protection readback and durable session ownership,
including an explicit risk baseline and account authorization. Astra Medium is
recommended for this execution/state-integrity work; await reasoning-level
confirmation before implementation. Present the concrete account/contract/size,
exposure and stop/cleanup envelope for approval before any order test. The
PRAC-V2 read-only alias has not changed the broker execution guard. No M7.

Code checkpoint 4037fb1: 588 local Windows tests passed, zero failures/errors/skips;
CI for that change remains unverified. This evidence update is documentation-only.


## Practice checkpoint - September 28, 2026 HST

Branch `codex/practice-certification`, based on synchronized M6 checkpoint
`381fb4f9e540dca511cb837eeed9ee4324884f81`. The user authorized this phase after
an explanation of the separate order-test approval gate. Astra Medium applies.
[Plan and acceptance gates](PRACTICE-CERTIFICATION.md).

The read-only `MNQ-Pilot/Check-Practice-ReadOnly.cmd` launcher is prepared. It
prompts for credentials locally, then an exact eligible Practice account ID.
Transport rejects broker mutations even with inherited enable flags. Reports
contain bounded account/contract/count/schema evidence, never credentials/raw
history, under ignored `MNQ-Pilot/reports/practice-certification/`.

The user chose a dedicated Practice account and reports creating it. The earlier
breached-Combine alternative is not authorized and will not be implemented.
The September 30 discovery report returned four accounts, including a new ID;
all were blocked only by NAME_DOES_NOT_IDENTIFY_PRACTICE. The user confirmed the
new dedicated account uses the PRAC-V2 numeric naming format. Read-only discovery
now accepts that bounded format while retaining simulated/canTrade/balance and
prohibited-class checks. Names remain hints, not authoritative account-type proof.
Broker execution authorization is unchanged and still rejects this alias.
Current blocker: rerun the read-only launcher and select the API ID displayed
beside the new account (do not infer it from the account-name suffix). Verify
contract and empty-account evidence before further integration. Reports remain
local/ignored. No breached-Combine exception was implemented.
No account, contract, quantity or order-test envelope is approved
for submission yet. No Practice runner was started, no broker order sent, and no
runtime database or backup modified. New broker adapter remains disabled/unwired.
After the user completes the check, inspect the new report and continue normalized
readback/session integration. Never treat a preflight PASS as certification or
complete reconciliation evidence. Preserve M5 uncertainty/native-protection rules.
Do not use the older Start-Practice.cmd runner as a shortcut. Stop before M7 or
funded/live activation. Latest local offline suite: **588 passed / 0 failed / 0 errored / 0 skipped**
on Windows Python 3.12.10 (September 30 naming fix). CI for this fix is not yet
verified. Prior code `0b84f2c` passed all four Windows/macOS Python 3.11/3.12 CI
jobs with 585 tests (CI 36512853657). Certification remains pending. Account selection
is a console ID prompt after the credential dialog, not a second popup.

## Current checkpoint - M6 offline accepted, September 28, 2026, 14:36 HST

Branch `codex/m6-research-platform`, based on synchronized M5 checkpoint
`91da5e4a3ffcb338777621f9d929045eb008b70c`. The user authorized M6 before broker
activation. [M6 report](M6-RESEARCH-PLATFORM.md) lists all 14 changed files,
interfaces, usage and limitations. Full local offline suite: **576 passed /
0 failed / 0 errored / 0 skipped**, Windows Python 3.12.10. Implementation commit
`58b8aa85e860c3420dbcbadd7036b38d893aa7e9` is pushed to `origin/codex/m6-research-platform`
in the verified private GitHub repository. All four Windows/macOS Python 3.11/3.12
jobs pass 576 tests each with no failures/errors/skips
([CI 36503713738](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36503713738)). Local and remote
matched and the working tree was clean after the implementation push. This
subsequent documentation-only checkpoint records that evidence; code is unchanged.
Nothing was merged or force-pushed. No runtime data was published. Offline macOS
is CI-verified; authenticated macOS/provider or Practice validation was not run.

M6 adds overlapping independent candidate trials and a separate account
simulation over the same emitted candidates, reusing existing signals/risk/fills.
Immutable feature observations, appended outcomes/MAE/MFE, an experiment registry,
chronological purging/embargo, receipt-time cutoffs, frozen one-use holdouts and
paired shadow comparison are implemented. Failed runs and exclusions are retained.
Unknown open/pending exposure across missing data invalidates account results.
Independent outcome distributions are never reported as executable account equity.

No existing trading module, strategy/risk/order rule, running launcher or adaptive
selector was changed. No authenticated provider test, Practice launch or runtime
DB migration occurred. Runtime databases, recordings and backups were preserved
and remain excluded from Git. New evidence stores are separate and append-only.

Precautions: preserve the evidence store when comparing experiments; independently
verify dataset identity; predeclare split/cost/horizon assumptions; do not inspect
or reuse final holdouts during exploration. Receipt continuity is not exchange
completeness; trade-price excursions are not executable bid/ask evidence. Real
data research and forward-shadow acceptance remain required before promotion.
The CLI smoke and unit fixtures are synthetic correctness evidence only.

The new M5 broker adapter remains disabled and unwired. Next recommended work is
a separately approved provider-readback integration and controlled Practice
certification/activation plan, using Astra Medium for execution and uncertain
order outcomes. M7 AI research is also a separately approved phase. Do not begin
either automatically. This checkpoint supersedes historical next-phase text.

## Current checkpoint — M5 offline accepted, September 28, 2026, 14:07 HST

Branch `codex/m5-risk-execution`, based on synchronized M4 checkpoint `373b08a`.
The user authorized M5 phase work. [M5 report](M5-RISK-EXECUTION.md) lists all 13
changed files, interfaces, ownership and limits. Full local suite: **541 passed /
0 failed / 0 errored / 0 skipped**, Windows Python 3.12.10. Final commit/remote and
Windows/macOS CI evidence: implementation commit
`c971920bd6ed4450d35035bbd6726bdae31022c5` is pushed to
`origin/codex/m5-risk-execution` in the verified private GitHub repository.
All four Windows/macOS Python 3.11/3.12 jobs pass 541 tests on that exact commit
([CI 36501214163](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36501214163)).
Local/remote HEAD matched and the tree was clean after the implementation push;
this documentation-only checkpoint follows. Nothing was merged or force-pushed.

Original risk arithmetic and five paper fill methods were extracted with matching
ASTs; existing risk/fill/strategy behavior is preserved. Engine now calls the
shared entry gate and inherited paper-fill owner. M4 remains opt-in shadow.
New typed account/shadow risk evaluation cannot authorize Practice execution.
The new durable Practice adapter requires a separate deterministic account-risk
approval and existing ProjectX authorization, is disabled by default and is not
wired to any launcher. No authenticated provider call or Practice launch occurred.
Runtime databases, recordings and backups were neither changed nor published.

Recovery precautions: use one authoritative intent store per reserved account;
never resend DISPATCHING/UNKNOWN after restart, infer rejection from missing
orders, or cancel protection to clear a ledger. Require explicit complete/fresh
normalized broker evidence to reconcile. Actual provider readback integration
and controlled Practice certification are required before activating the new
adapter. No claim of real broker safety or authenticated macOS validation is made.

Next recommended phase is **M6 research platform**, after approval with Astra
Medium for methodology, immutable evidence and chronological validation. Broker
activation is separate. Stop here; M6 has not started. This section supersedes
historical next-phase instructions below.

## Current checkpoint — M4 complete, September 28, 2026, 13:07 HST

Branch: `codex/m4-decision-engine`, based on synchronized M3 checkpoint `3c59036`.
The user authorized M4 phase completion. [M4 report](M4-DECISION-ENGINE.md) contains
policy, API, evidence and the exact seven changed files. Full local tests:
**504 passed / 0 failed / 0 errored / 0 skipped**, Windows Python 3.12.10.
Implementation commit `06f43fa7fb4012f33139aae385b5385089f6a64f` is pushed to
`origin/codex/m4-decision-engine` in the verified private GitHub repository.
All four Windows/macOS Python 3.11/3.12 jobs pass 504 tests on that exact commit
([CI 36496083053](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36496083053)).
Local/remote HEAD matched and the tree was clean after the implementation push;
this documentation-only checkpoint follows. Nothing was merged or force-pushed.

M4 is an opt-in shadow decision layer. It preserves all 140 characterized legacy
candidates. It rejects opposing eligible candidates and ambiguous batches, checks
required features individually, and records deterministic priority/correlation/tie
outcomes. Outputs never authorize execution or risk. Source bindings and capture
serialization remain the caller's responsibility. Empirical depth is optional
archival evidence only; required empirical inputs are rejected. Regime
classification remains unavailable. No strategy, risk, order or production
Engine behavior changed. Runtime data/backups remain untouched and unpublished.
No new authenticated provider or authenticated macOS test was performed.

Next recommended phase: **M5 risk/execution boundaries**, requiring approval and
Astra Medium design/review for account state, durable intents, duplicate protection
and uncertain order outcomes. Preserve existing safeguards; do not launch Practice
or enable broker execution without separately authorized scope. M5 is not started.
This section supersedes historical next-phase instructions below.

## Current checkpoint — M3 complete, September 28, 2026 HST

M3 typed agent interfaces are implemented and locally verified on
`codex/m3-agent-interfaces`, based on synchronized M2 checkpoint `5688d7f`.
See [M3 phase report](M3-AGENT-INTERFACES.md) for contracts, integration rules,
verification and exact files. Local tests: **481 passed / 0 failed / 0 errored /
0 skipped**, Windows Python 3.12.10. Implementation commit
`43f3784138735894de638681e2a0b6a5b5381164` is pushed to its matching upstream in
the private GitHub repository. All four Windows/macOS Python 3.11/3.12 jobs pass
481 tests on that exact commit ([CI 36414166787](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36414166787)).
Verified September 28, 2026, 01:13 HST: the tree was clean, local/remote matched,
and no runtime data was published. This documentation-only checkpoint follows;
no merges or history rewrites. This section supersedes older next-phase instructions.

TechnicalAgent, OrderFlowAgent, RegimeAgent and ContinuationStrategyAgent are
opt-in deterministic interfaces. Production dispatch and strategy/risk/order
rules are unchanged. All 140 characterized legacy signals remain identical.
Regime classification stays explicitly unavailable; empirical depth retains
provider-unverified/trading-unauthorized labels. Both preserved depth captures
passed read-only boundary checks; databases, recordings and backups are unchanged.
No provider connection or authenticated macOS test was performed.

Next recommended phase: **M4 deterministic decision engine**, after user approval.
Use Astra Medium for arbitration design, conflicting/correlated inputs, validity
and candidate attribution. M4 has not started. Do not activate empirical metrics
in trading or interpret observations/candidates as account/risk authorization.

## Historical checkpoint — September 25, 2026, 00:53 HST

The user explicitly authorized best-supported empirical assumptions to progress
M2 without waiting for provider answers. See [empirical phase report](M2-EMPIRICAL-POLICY.md).
**M2 bounded empirical engine COMPLETE WITH DOCUMENTED LIMITATIONS.** A separate
observational mode is implemented; strict capability gating and existing trading
behavior are preserved. Branch: `codex/m2-order-flow-engine`;
starting HEAD: `ed98533`. Provider questions are now optional follow-up for
production assurance, not a blocker for the empirical engine. M3 has not started.
Implementation HEAD: `f869e9c19c246c57be7bbddc54ee881e410d0a3e`, pushed to
`origin/codex/m2-order-flow-engine` in the private GitHub repository. Working
tree was clean and upstream synchronized after that push; this evidence-only
documentation checkpoint follows it. No branches were merged or history rewritten.

Verification: **464 passed / 0 failed / 0 errored / 0 skipped**, Windows
Python 3.12.10. Both preserved captures (16,742 observations total) replayed
read-only with unchanged hashes, unchanged strict results, retained discrepancy
counters and eligible final empirical metrics. No new authenticated session or
runtime database migration; backups preserved. All four Windows/macOS Python
3.11/3.12 jobs pass the same 464 tests on the exact implementation commit
([CI 36126131778](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36126131778)).
Authenticated macOS remains untested.

Next: M3 typed agent interfaces, only after user approval. Use Astra Medium for
interface design across shared state/feature boundaries. Do not connect empirical
metrics to trading decisions or present the heuristic as verified full depth.
The offline `--empirical` replay option and shared observer API are documented
in the phase report. Provider assurance and production depth integration remain
explicit follow-up work; the original production guarantee is not accepted.

## Historical checkpoints

The provider-blocker language below predates and is superseded by the explicit
September 25 authorization for empirical observations. It remains relevant to
claims of verified production depth, which this authorization does not establish.

September 24 HST acceptance follow-up: [provider question packet and answer-to-test
plan](M2-PROVIDER-QUESTIONS.md) prepared; **not sent, response pending**. Further
public research did not establish new provider guarantees. SDK local snapshots
and a fixed wait are not provider bootstrap evidence. Next required external
step: request provider-authored clarification using the packet. Resume the
already-authorized M2 adapter/validation work from the response; do not start M3
or silently narrow acceptance. This checkpoint changes documentation only.

Current M2 phase authorization (September 23 HST): work through M2 without
routine increment approval stops; AGENTS.md records the new cadence. See
[M2 engine/acceptance report](M2-ORDER-FLOW-ENGINE.md). Shared typed metrics,
a bounded ProjectX observational adapter and hash-bound capture replay are
implemented on `0971380`. Local Windows and all four Windows/macOS Python
3.11/3.12 CI jobs pass 449 tests, 0 failed/errored/skipped (run 35942812599).
Live depth features stay
unavailable: public provider evidence still does not verify bootstrap completion,
mutation/atomicity and continuity guarantees. M2 acceptance remains open; this
is an external protocol-evidence gate, not another increment approval request.
Existing trading/risk/order behavior, runtime databases and M1 acceptance are
unchanged. Branch: `codex/m2-order-flow-engine`, based on `c561f83`. No M3.
The earlier per-increment stop instructions below are historical and superseded.

Latest M2 result (September 23 HST): [depth discrepancies and recovery
validation](M2-DEPTH-RECOVERY-VALIDATION.md) passed controlled API transport
recovery on `e587ac7`. First connection: 745 valid observations including 100
post-ack, planned stop. Fresh pinned-contract connection: 7,755 valid including
7,110 post-ack; normal duration stop. Zero invalid/foreign records; both acked
and closed cleanly. Both startup streams include Reset and sentinel observations.
Recovery best prices agree 1,226/1,226; quantities agree 1,224/1,226. The two
transient quantity discrepancies remain evidence, not silently corrected.
Full book completeness, provider continuity and production auto-recovery remain
unverified. All four Windows/macOS CI jobs pass 413 tests, 0 failures/errors/skips.
Authenticated macOS remains untested. Captures and databases are not published.
M1 stays accepted with documented limitations. M2 bootstrap/recovery work remains
on the roadmap; no production integration, metrics or trading changes were made.
Next proposed increment: resolve/document provider bootstrap/quantity/continuity
contract and review fail-closed adapter design (Astra Medium). Stop for approval;
do not advance M3 or later phases. Branch remains `codex/m2-depth-semantics`.

Prior M2 result: [API-only validation](M2-API-DEPTH-VALIDATION.md) passed on
`7b68023`: 8,987 valid observations, ack, clean duration stop, largest batch 1,187.
400 tests pass in all four Windows/macOS CI jobs. Absolute-volume reconstruction
has three post-ack comparison discrepancies; completeness/readiness remain
unknown. Next: investigate those discrepancies and depth startup/reset/reconnect
semantics (Astra Medium), before production integration. Browser DOM comparison
is not a prerequisite for API capture. M1 remains accepted; no trading changes.
Stop before the next major increment; preserve the ignored raw capture.

September 22 M2 update: [DOM comparison attempt](M2-DOM-CHECK-2026-09-22.md)
was inconclusive. TopstepX disconnected the browser with a multiple-sessions
warning after API startup, and the probe stopped at its 1,000-payload batch
limit before acknowledgement. No synchronized quantity or depth recovery
validation was obtained. Next: bounded large-startup diagnostic support and
provider-permitted DOM/API comparison; Astra Medium recommended. No production
depth integration or trading changes. M1 remains accepted with limitations.

Updated **2026-09-21, 23:50 HST**. Branch `codex/m2-depth-semantics`.
Tested application commit: `a69164ed9a2c4f6910304d38716f0edb4ec6ea08`.
This closeout checkpoint changes documentation only; its commit follows that fix.

**M1 ACCEPTED WITH DOCUMENTED LIMITATIONS.**
[Final evidence](M1-LIVE-VALIDATION-2026-09-21.md) and [closeout](M1-CLOSEOUT.md).
Both initial and recovery tails returned empty just after the minute boundary;
bounded retries recovered both. Candles visibly render and continue across a
minute boundary after automatic reconnect. Replay: 1,398 records / 566 applied
prints / 2 epochs / parity true. Audit: 822 valid-provenance prints, zero anomalies;
SQLite integrity ok. Entries disarmed, adaptive disabled, flat throughout observed
checks. Isolated feed stopped; launcher can be closed. Preserve all artifacts in
`C:\Users\vince\AppData\Local\Temp\MNQ-Pilot-M1-tail-fix-56h19jfj\MNQ-Pilot\data`.
Original runtime databases/backups unchanged; no trading/risk/order changes.

**397 passed / 0 failed / 0 errored / 0 skipped**, local Windows and each of four
Windows/macOS Python 3.11/3.12 exact-code CI jobs (run 35684802704).
Authenticated macOS remains untested. Accepted limits: unknown calendar intervals
unavailable, cache revision refresh/shared quota deferred, readiness diagnostic.
Scheduled follow-up remains paused. M1 acceptance gates are closed for bounded scope.

Next recommended increment: **M2 provider depth quantity/bootstrap/recovery
validation**, requiring **Astra Medium** for provider semantics and state integrity.
No production depth adapter or new trading behavior is approved by M1 acceptance.
Stop here and wait for the user's next-increment approval. No merges.

- Current increment: [offline depth semantics study](M2-DEPTH-SEMANTICS.md).
  Compare absolute volume, absolute currentVolume and additive volume against
  same-stream best-price notifications. Both volume hypotheses match all 85
  prices; quantity checks match 85/85 for absolute volume versus 25/85 additive.
  This supports absolute volume but is not independent DOM evidence. Absolute currentVolume
  yields an empty ladder. 21 absent-level zero updates prevent naive reuse of
  the strict synthetic delete rule. No production adapter or readiness promotion.
  Next evidence: matched DOM quantities and controlled startup/recovery, with
  sentinel timestamps kept separate from fresh trade-flow observations.
  Windows Python 3.12.10 offline suite: **389 passed / 0 failed / 0 errored /
  0 skipped**, 11.025 seconds, including 11 new semantics tests. Real input hash
  unchanged and all aggregate comparisons reproduced. New-increment macOS CI
  pending at commit time; no additional authenticated session or runtime change.
- Prior result: [first real depth capture](M2-DEPTH-LIVE-CHECK.md), September 21.
  User activated Level 2; one read-only MNQZ6 capture passed transport criteria:
  1,000 accepted / 0 invalid / 0 foreign, acknowledgement and clean bounded stop.
  392 pre-ack events include 391 year-0001 timestamps; 608 post-ack events have
  current timestamps. Startup events cannot be assumed fresh feature inputs.
  Depth delivery is observed; snapshot/deletion/recovery semantics and DOM
  comparison remain open. Preserve the ignored capture; no live book integration.
- Prior increment: [standalone read-only depth probe](M2-DEPTH-PROBE.md).
  Level 2 activation is now user-confirmed and API depth delivery observed.
  Implemented bounded sanitized evidence capture, with no book/feature/runtime
  integration or automatic reconnect. No authenticated capture during development.
  Next: verify provider startup/quantity/reset semantics and DOM correspondence
  before adapter implementation. Book bootstrap/reset semantics remain unverified.
  Full Windows Python 3.12.10 offline suite: **378 passed / 0 failed / 0 errored /
  0 skipped**, 11.228 seconds; 16 new focused tests. Exact commit CI run 35413263220
  passed all four Windows/macOS Python 3.11/3.12 jobs, each 378/0/0/0. One Windows
  authenticated depth diagnostic now ran; no runtime DB access or macOS live test.
- Prior increment: [provider depth feasibility review](PROJECTX-DEPTH-REVIEW.md).
  User reports Topstep API access only, no Level 2, and two separate Bookmap
  subscriptions: Global for the platform and BookmapData CME for the raw feed.
  ProjectX depth is documented, but bootstrap/deletion/continuity semantics and
  account entitlement are not verified. Do not wire it into the synthetic book.
  Subsequent Bookmap API FAQ review identified delayed futures-development and
  non-display licensing restrictions. The user's new direction is to test
  TopstepX depth; no Bookmap bridge is implemented. This supersedes the prior
  Bookmap-first recommendation, without asserting a Level 2 purchase occurred.
- Prior M2 scope: [synthetic depth state](M2-SYNTHETIC-BOOK.md), offline
  bootstrap/update/invalidation atop the immutable depth input contracts.
- Completed and reviewed: 13 new book-state tests; full Windows Python 3.12.10
  suite **362 passed / 0 failed / 0 errored / 0 skipped**, 11.107 seconds.
  Exact `15c49e8` CI run 35411986251 passed all four Windows/macOS Python 3.11/3.12
  jobs, each 362/0/0/0. Synthetic state is never
  treated as proof of a complete exchange book or live readiness.
- Completed/reviewed first increment: 17 new schema tests; full Windows Python
  3.12.10 suite **349 passed / 0 failed / 0 errored / 0 skipped**, 10.995 seconds.
  Exact `8be8a7e` CI subsequently passed all four Windows/macOS Python 3.11/3.12
  jobs, each 349/0/0/0 (run 35411371628). No live verification implied.
- No production book adapter, runtime integration, calculated order-flow features,
  strategy/risk/order changes, or runtime database modification.
- Dependency assessment: schemas and synthetic tests do not depend on live M1
  paths. Reassess and stop for material risk before using live prints, bars,
  handoff or reconnect in M2. Depth delivery is observed, but book semantics and
  continuity are not certified.
- Preserve the original databases/backups and prior isolated capture code.
  Use a fresh isolated committed checkout for the deferred real-provider check.
- Astra Medium remains recommended for M2 book-state design and live integrity
  review. The user superseded further synthetic observations with provider
  verification first. This probe is diagnostic only; it does not certify the
  deferred M1 gates or depth availability. See the increment report for tests.
  The next increment requires user approval.

---

# Archived checkpoint — candlestick investigation

Updated **2026-09-18 HST**. M1 acceptance and M2 are paused by user request.
See [CANDLESTICK-INVESTIGATION.md](CANDLESTICK-INVESTIGATION.md).

- Branch `codex/m1-closeout`, investigation base `da0b9e0`.
- Confirmed display defect: validated history is lost from the UI when strict
  trading warmup fails. This path exists in the original baseline; it is not
  proven to be a new subscription regression.
- Fix: bounded display-only historical candles in `chart.bars`, separate from
  engine market/readiness, with overlap exclusion and safe stage diagnostics.
- Windows offline suite: **332 passed / 0 failed / 0 errored / 0 skipped**.
  Strategy/risk/order logic and original databases/backups are untouched.
- Isolated authenticated verification restored 100 visible historical candles
  from 12,511 downloaded MNQZ6 bars, retained after `tail_download` validation
  failure. Zero live prints arrived. Feed stopped, entries disarmed. Active-session
  print delivery and handoff/reconnect continuity remain unverified.
- Verified CI for `cfc16ea1b10464ef56448d0e0ae1ccb23e2095f9`:
  [run 35410774972](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35410774972),
  Windows/macOS Python 3.11.9 and 3.12.10, each **332/0/0/0**.
  This establishes offline portability, not authenticated macOS operation.
- At 2026-09-18 14:53 HST the isolated feed was stopped/disarmed, no position
  or pending order. No new provider request was made during the weekend closure.
  Next regular opening: Sunday September 20, 18:00 New York / 12:00 HST,
  subject to provider availability and any exchange schedule exception.
- Before collecting new evidence, use a fresh isolated copy of the committed
  code; the prior isolated capture uses an earlier in-progress code digest.
  Preserve that copy and its artifacts for reproducibility.
- Pass criteria: successful historical handoff; fresh MNQZ6 receipt identity;
  visible candle updates across a completed-minute boundary; no duplicate seam
  minutes or unexplained gaps; disarmed throughout; valid nonempty capture and
  matching offline replay using identical code. Then, only after regression
  verification succeeds, resume controlled automatic reconnect acceptance.
  Fail/stop on warmup failure, missing/stale receipts in an active session,
  capture invalidity, identity anomaly, parity mismatch, or unexpected position.
- Next: finish regression verification before resuming M1 acceptance. Astra
  Medium remains appropriate for provider/handoff and replay-integrity work.

---

# Archived checkpoint — M1 closeout

Updated **2026-09-18 HST**. User requested finishing M1. Full sign-off is still
pending; see [M1-CLOSEOUT.md](M1-CLOSEOUT.md) for precise evidence and blockers.

- Branch: `codex/m1-closeout`, from clean local/remote
  `be94d7ef3c8b6ba55d9c73de9293e2f5dc88a60a`.
- Scope: bounded subscription acknowledgement handling, source-bound MNQ Labor
  Day override, acceptance review and read-only runtime inspection.
- Final local offline suite: **328 passed, 0 failed, 0 errored, 0 skipped**,
  Windows Python 3.12.10, 10.779 seconds. The original golden artifact remains
  unchanged; only exact intended calendar diagnostics differ under the new policy.
- Tested/pushed implementation: `3bf4ed74b31887eb0ba8a5a3a0688a5da6d1bf76`.
  [CI run 35394334872](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35394334872)
  passed Windows/macOS on Python 3.11.9 and 3.12.10, each **328/0/0/0**.
  This verification follow-up changes documentation only; final response records
  its final HEAD. Authenticated desktop/provider workflows remain untested.
- Origin remains private `https://github.com/Vincent911S/MNQ-PILOT.git`.
  The implementation checkpoint is clean and tracks `origin/codex/m1-closeout`;
  staged/history review found no runtime artifacts or secret candidates.
- No strategy/risk/order-rule change, live activation, schema migration, merge
  or M2 work. Shared transport startup timing changes, including for Practice;
  no Practice runner or authenticated provider test was executed.
- The selected `shadow-independent.sqlite` and original backup pass integrity;
  all five original table hashes match. All 735,026 prints remain legacy unknown,
  so the real recording cannot certify the new provenance or reconnect path.
  Source/backup database and WAL hashes were unchanged by read-only inspection.
- Keep the original backup in its existing location. Other journals can still
  require their own backup-before-migration on Connect. Avoid concurrent writers
  or OneDrive synchronization of active SQLite/WAL files.
- Remaining: controlled data-only provider/reconnect capture and offline parity;
  remaining calendar evidence or explicit acceptance of unavailable dates;
  disposition of provider cache revisions/shared quota coordination. Readiness
  stays diagnostic. No implied waiver or automatic advance to M2.
- The user has been asked whether they can operate the existing dashboard for
  controlled data-only validation. No credentials should be sent in conversation.

---

# Archived checkpoint — verified recording evidence audit

Updated **2026-09-18 HST**. This checkpoint records the completed bounded M1
offline recording-evidence auditor.

- Branch: `codex/recording-evidence-audit`, based on verified calendar-policy
  checkpoint `ffa8920b360ea40ccef44fded3c8d8724dbbd1a1`.
- Tested implementation commit: `2deed997c503c7b9e6a5b17d051963b6d1a8437a`.
  The documentation-only follow-up leaves that tested code unchanged.
- The new `audit-recording` CLI requires `--database`; optional JSON output is
  exclusive-create. The audit uses a read-only SQLite snapshot, bounded streaming,
  typed validation, exact contract/connection groups, and sanitized reason codes.
- Scope is `persisted_prints`. Journaled rows are not necessarily engine-applied
  inputs. Provider delivery, session completeness, replay parity, readiness, and
  strategy performance remain unverified.
- Forward local receipt holes and negative receive/event skew are diagnostic
  observations, not proof of provider loss or structural invalidity. Legacy rows,
  malformed evidence, scan truncation, and exact status semantics are documented
  in [RECORDING-EVIDENCE-AUDIT.md](RECORDING-EVIDENCE-AUDIT.md).
- No runtime database or recording was opened. Tests use synthetic temporary
  fixtures only. No credentials, network/provider connection, broker action,
  trading logic, strategy setting, risk rule, schema migration, or default data
  directory change is included.
- Local Windows Python 3.12.10 offline verification passed **321 tests, 0 failed,
  0 errored, 0 skipped** in 11.536 seconds. The 14 focused synthetic auditor
  tests include a held-open WAL snapshot case.
- [CI run 35390225734](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35390225734)
  passed all four jobs with **321 passed, 0 failed, 0 errored, 0 skipped** each:
  macOS 3.11.9 (`105746599440`), macOS 3.12.10 (`105746599645`), Windows 3.11.9
  (`105746599654`), and Windows 3.12.10 (`105746599743`).
- Authenticated repository metadata confirmed `Vincent911S/MNQ-PILOT` is private.
  Pre-commit review scanned 175 blobs with no forbidden paths, secret-pattern
  candidates, or tracked ignored files.

**Controlled provider collection and exact holiday evidence remain separate
authorization boundaries. No further increment is authorized by this handoff.**

---

# Archived checkpoint — source-verified calendar policy

Updated **2026-09-17 23:04 HST / 2026-09-18 09:04 UTC**. This checkpoint records
the current bounded M1 calendar policy increment. Sol handled research and
implementation; Luna updated documentation; Astra reviewed architecture and
integration.

- Branch: `codex/calendar-policy`, based on full baseline
  `7141a5d1b8f8f52bc91acc2f1b43695d48299780`.
- Origin: private `https://github.com/Vincent911S/MNQ-PILOT.git`. No merges,
  history rewrites or force pushes. The implementation commit is
  `953574ed278b033b5f4d00c6da261d4f5539dd34`; local and remote HEAD match on
  `codex/calendar-policy` and the upstream origin is clean.
- Latest increment: strict source-evidence binding and validation in
  `CoverageCalendar` and the shipped calendar policy. CME regular hours,
  holiday-affected ranges and the quarterly expiry rule were reviewed, but no
  real holiday interval overrides were added.
- Exact interval/date binding is enforced; missing or malformed shipped policy
  fails closed. Legacy synthetic and replay specifications remain compatible.
- `previous_session` skips explicitly verified closed dates, but never skips an
  unknown date. This preserves the required session identity and fail-closed
  behavior.
- Trading, risk, execution and runtime state are unchanged. No readiness trading
  gates are enabled.
- Local verification: **307 passed, 0 failed, 0 errored, 0 skipped**, Windows
  Python 3.12.10, 10.433 s. The sole early failure was a metadata-hash assertion,
  not a trading regression; the final local run is clean.
- CI run [35295583902](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35295583902)
  passed all four jobs, each with **307 passed, 0 failed, 0 errored, 0 skipped**:
  macOS 3.12.10 (`105447338998`), macOS 3.11.9 (`105447339213`), Windows 3.11.9
  (`105447339220`) and Windows 3.12.10 (`105447339221`).
- The final docs-only follow-up leaves the CI-tested code unchanged. No
  authenticated provider tests were run; existing runtime databases and recordings remain untouched
  and no runtime data was pushed.
- The docs-only follow-up final HEAD is recorded in the final user response; the
  implementation SHA above is the tested revision.
- Commit/push verification is complete for the implementation commit above. No
  broker or runtime action was performed.
- Repository audit scanned 166 objects: 0 secret candidates, 0 forbidden paths,
  and 0 tracked ignored files.
- The verified database backup remains preserved; see
  [RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md) for its
  exact path and precautions.

**Next scope requires explicit approval: controlled provider market-data evidence
collection and actual MNQ holiday interval evidence.** Provider credentials
require explicit authorization. This remains M1 work; M2/order-flow work has not
begun.

---

## Archived prior checkpoint — bounded coverage-driven history

Updated **2026-09-17 02:08 HST / 12:08 UTC**. The user approved this discrete M1
increment. Implementation, local verification, remote checkpoint and exact-revision
CI verification are complete. Stop before another increment.

- Branch: `codex/coverage-history`, from clean local/remote checkpoint
  `0abd74c933d242a49974efb4150a3739e2705803` on `codex/m1-acceptance-ci`.
- Implementation/tested SHA: `9b1cc6121fd38e972b6ec028605f02700b453672`.
  The CI verification follow-up changes only this handoff and COVERAGE-HISTORY.md;
  the final response records its exact local/remote SHA and upstream state.
- Origin: private `https://github.com/Vincent911S/MNQ-PILOT.git`. Push only this
  feature branch. No merges, history rewrites, force pushes or deleted refs.
- Latest completed feature: typed calendar/feature retrieval plans, bounded
  history request/row/cache budgets and verified-closure cache reuse. Ordinary
  14-day history is preserved and can extend to 28 days for older requirements.
  See [COVERAGE-HISTORY.md](COVERAGE-HISTORY.md) for behavior and exact files.
- Local tests: **297 passed, 0 failed, 0 errored, 0 skipped**, Windows Python
  3.12.10, 11.374 s. Offline network guard active; synthetic/mock data only.
- Trading formulas, risk settings and execution rules are unchanged. More
  complete history can affect feature values when the old lookback was deficient.
  No readiness trading gates, broker activity or live activation was added.
- Runtime databases and the verified pre-provenance backup remain untouched;
  preserve paths and precautions in [RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md).
  No schema/version migration is introduced by this increment.
- Working tree was clean at resume and after the implementation commit/push.
  Local/remote HEAD matched; upstream had zero ahead/behind. History scanning
  checked 154 blobs: no forbidden paths, secret-pattern candidates or tracked
  ignored files. Repeat clean-state/remote checks after this docs-only follow-up.
  The existing baseline and other branches/tags remain intact.
- Known limits: unverified real holiday/expiry schedules, prior-session search
  capped at 31 days, no authenticated provider evidence, per-contract cache limit
  rather than a total disk quota, no streaming HTTP byte limit. OHLCV history is
  still approximate and cannot create trade-level order flow. Unknown empty
  downloads can still cause observed-live fallback.
- [CI run 35219158386](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35219158386)
  passed all four Windows/macOS × Python 3.11.9/3.12.10 jobs at the tested SHA.
  Job logs confirm **297 passed, 0 failed, 0 errored, 0 skipped** in every job.
  This verifies the macOS offline suite; desktop/authenticated workflows remain
  untested. Documentation-only follow-ups do not rerun unchanged tested code.

**Next recommended increment: source-verified calendar policy and remaining M1
coverage acceptance.** Provider evidence requires separate explicit authorization.
Do not start M2/order flow, agents, readiness trading gates or another increment
without approval. Retain the original database backup before any future schema
work and avoid syncing open SQLite/WAL files across hosts.

---

## Archived M1 acceptance and CI handoff

Updated **2026-09-17 01:46 HST / 11:46 UTC**. The user approved
calendar/session/DST/adaptive acceptance tests and offline Windows/macOS CI.
Implementation, local verification and remote CI verification are complete.
Do not begin another increment.

- Branch: `codex/m1-acceptance-ci`, from verified local/remote
  `be97af4c05be5e9cb68954af9aec6b968e93eeea` (`codex/replay-bundles`).
- Implementation/tested commit: `31397ceea1f67acb85c70a221f453f6979744f7a`.
  The verification follow-up changes only this handoff and the acceptance record;
  final session output records its exact local/remote SHA and upstream status.
- Origin: private `https://github.com/Vincent911S/MNQ-PILOT.git`. Only this feature
  branch is authorized for this push. No merges, force pushes or history rewrites.
- Local suite: **280 passed, 0 failed, 0 errored, 0 skipped**, Windows Python
  3.12.10, 10.215 s. The new offline runner blocks non-loopback socket traffic and
  clears broker environment variables. No provider credentials or orders used.
- CI matrix: all four Windows/macOS × Python 3.11.9/3.12.10 jobs passed, each
  with **280 passed, 0 failed, 0 errored, 0 skipped**. Verified from job logs for
  [run 35175658046](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35175658046).
  Dependencies/Action revisions are pinned and Git permissions read-only.
  macOS offline testing is now verified; macOS launchers and authenticated
  provider/broker behavior remain untested. Documentation-only follow-up commits
  do not rerun the unchanged tested code.
- Application source, trading logic, strategy/risk settings and runtime databases
  are unchanged. Only tests, CI infrastructure, attributes and docs were added.
- The tree was clean on resume and matched the tested implementation commit.
  Commit/push verification of this documentation update must confirm clean local
  state, upstream tracking and matching local/remote HEAD.

Read [M1-ACCEPTANCE.md](M1-ACCEPTANCE.md) for exact cases, changed files and CI
limits. The original golden fixture remains pinned; no strategy expectations
were regenerated. Tests assert real session anchors, missing/unknown coverage,
and effective adaptive-control transitions as well as live/offline parity.

Retain the runtime database and pre-migration backup listed in
[RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md). No schema
change or migration was performed during this test/CI increment. Runtime data,
logs, captures and credentials remain excluded from Git.

**Next recommended increment: coverage-driven historical retrieval within
explicit request/storage budgets.** Calendar/provider evidence gaps still prevent
claiming all of M1 complete. No L2, agent orchestration, readiness trading gates,
AI automation or live activation has begun. Await approval before further work.

---

## Archived replay-bundle handoff (superseded by the checkpoint above)

Updated **2026-09-16 16:28 HST / 2026-09-17 02:28 UTC**. The approved next M1
increment is complete. Stop before starting another implementation increment.

- Branch: `codex/replay-bundles`, based on verified local/remote checkpoint
  `6d1a7b2bc7a2bbac0c5819441d3f883c44ba684a` (`codex/reconnect-recovery`).
- Phase HEAD is the commit containing this handoff; resolve with
  `git log -1 --format=%H -- docs/SESSION-HANDOFF.md`. The final session response
  records the exact local/remote commit after the authorized feature-branch push.
- Origin remains private `https://github.com/Vincent911S/MNQ-PILOT.git`.
  Push only this branch and configure its upstream. No merges, history rewrites,
  force pushes or branch deletions; all earlier checkpoints stay intact.
- Final suite: **266 passed, 0 failed, 0 errored, 0 skipped**, Windows Python
  3.12.10, 8.459 s. `git diff --check` passes. **macOS remains untested.**
- Initial working tree was clean. Commit the phase and verify a clean tree,
  matching local/remote HEAD and zero ahead/behind; final response reports these.

Implemented opt-in bounded capture of applied paper-engine inputs, versioned
self-contained bundles with historical/contract/epoch/gap/control evidence,
offline replay and a full normalized-outcome comparison. Capture remains off
by default, memory-only and limited to fresh flat engine starts. It is controlled
through local API endpoints, with credential-free CLI replay. Incomplete captures
are refused; export before the next Connect/source change/restart. Legacy CLI
CSV export now retains identities and refuses mixed exports, and CSV replay
resets across epoch/time gaps. Details and all changed files:
[REPLAY-BUNDLES.md](REPLAY-BUNDLES.md).

The instrumented App and offline replay match an independently generated golden
from prior commit `6d1a7b2`, including one fill, three blocked decisions and full
feature/readiness/account/trade state after UUID/source normalization. Tests also
cover history success/fallback, stale receipts, same-socket gaps, reconnects with
an open position, malformed input, capture limits and API authorization. Signals,
strategy parameters, risk rules and live execution behavior remain unchanged.
Legacy CLI results across previously ignored gaps can intentionally differ.

No authenticated market connection, broker order, new runtime migration or runtime
rewrite occurred. The existing migrated all-hours database and its retained
pre-migration backup were rechecked read-only: integrity OK, original counts and
hashes unchanged (735,026 prints, 27 trades, 2 state, 138 events, 80 decisions),
SQLite user_version 0. Preserve the source and backup at the exact paths in
[RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md). Other
unmigrated journals still require their own verified backup on first use.
Bundles ending `.mnq-replay.json` are excluded by Git; keep reports under `data/`
or `reports/`. The committed golden fixture contains only synthetic regression data.

**Next recommended increment: M1 acceptance hardening — calendar/session/DST and
adaptive-transition replay fixtures, plus offline Windows/macOS CI.** Provider
delivery completeness, product-specific holiday coverage and longer-lookback
budgets remain unresolved. Applied-input parity does not certify every live
lifecycle or strategy performance. No M2/order flow, agents, AI automation,
readiness trading gates or live activation have started. Await approval.

---

## Archived reconnect handoff (superseded by the checkpoint above)

Updated **2026-09-16 16:01 HST / 2026-09-17 02:01 UTC**. The user approved
continuing the roadmap's next M1 increment. Implementation and offline validation
are complete; stop before beginning another major increment.

- Branch: `codex/reconnect-recovery`, based on verified local/remote
  `1de41fe6117a6fd395d87a099049efda7f595d59` (`feat/feature-readiness`).
- Phase HEAD: the commit containing this handoff; resolve with
  `git log -1 --format=%H -- docs/SESSION-HANDOFF.md`. The final response records
  the exact commit and verified remote state after publication.
- Origin: private `https://github.com/Vincent911S/MNQ-PILOT.git`. Publish only
  this feature branch and configure its upstream. No merges, force pushes,
  history rewrites or branch deletions; baseline and earlier checkpoints retained.
- Test result: **245 passed, 0 failed, 0 errored, 0 skipped** (Windows, 7.652 s).
  macOS remains untested. No broker credentials or authenticated connection used.
- Working tree before implementation was clean. After the phase commit, verify
  it is clean and local/remote/upstream agree; report any deviation explicitly.

Completed: unique receipt identity per socket epoch; typed journal gap evidence;
independently cancellable history attempts; flat-account historical recovery;
open-position delivery while deferring reseeding; shared market reset/handoff;
and epoch-aware dashboard tick backtests. Recovery extends the existing warmup
disarm guard to reconnects. Signal formulas, strategy parameters, risk rules and
order code are unchanged. See [RECONNECT-RECOVERY.md](RECONNECT-RECOVERY.md) for
semantics, exact changed files, tests and known limitations.

The migrated all-hours runtime database and its pre-migration backup were verified
read-only again: integrity OK and all original row hashes/counts unchanged
(735,026 prints, 27 trades, 2 state rows, 138 events, 80 decisions). No runtime
migration was repeated, and no runtime data was committed or pushed. Preserve
both files. The exact paths and first-Connect precautions remain in the archived
handoff below and [RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md).
Other unmigrated journals still require their own verified backup on first use.

**Next recommended phase: versioned replay bundles containing historical context,
contract/epoch/gap evidence and recovery boundaries, with golden live/offline
feature and decision parity fixtures.** Remain in M1. The current CSV path does
not reconstruct all live lifecycle state; legacy CLI replay/export still consumes
the Print-only compatibility adapter. Full decision parity is not yet certified.
No L2, agent orchestration, readiness trading gates or live execution activation
has begun. Do not start the next increment without approval.

---

## Archived readiness handoff (superseded by the checkpoint above)

Updated **2026-09-16 10:52 HST / 20:52 UTC**. The user authorized offline
migration verification and then calendar-aware feature readiness. Both are
complete. **Stop here; another major phase requires approval.**

## Current checkpoint

- Branch: `feat/feature-readiness`, based on verified local/remote checkpoint
  `f6a567abcd67dd439c3c020145d3c052e4e0407b` from `feat/recording-provenance`.
- Phase commit: the commit containing this handoff revision; resolve its exact
  hash with `git log -1 --format=%H -- docs/SESSION-HANDOFF.md`.
- Authorized publication: push only this feature branch and set its upstream
  to `origin/feat/feature-readiness`. Final remote-hash and clean-tree checks are
  reported in the session's final response. Origin remains the verified private
  `https://github.com/Vincent911S/MNQ-PILOT.git` repository.
- No merges, rebases, force pushes or branch deletions. Main/baseline and the
  recording-provenance checkpoint remain intact. No runtime data is published.

## Real migration result

The selected all-hours database was migrated offline at **20:37:44 UTC**:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\data\shadow-independent.sqlite`

Its retained, verified pre-migration backup:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\data\backups\shadow-independent-before-provenance-69971429eae14a0891ecac5021cb41be.sqlite`

Pre/post counts: prints **735,026/735,026**, trades **27/27**, state **2/2**,
events **138/138**, decisions **80/80**. All original ordered-row hashes and
schema definitions match. Only `print_provenance` was added, with zero rows;
all legacy prints remain unknown. `PRAGMA user_version` stays 0; new receipt
schema is version 1. **Dropped/rewritten/quarantined: 0/0/0.**

The backup passed full integrity and table-hash comparisons before CREATE was
allowed. Full post-migration integrity and foreign-key checks passed. Source
and backup were rechecked read-only after implementation with identical hashes.
No synthetic receipts were written to runtime data. `shadow.sqlite` remains
unmigrated. See [the verification report](RUNTIME-MIGRATION-VERIFICATION.md).

On the next all-hours Connect, the existing table should be reused. A different
unmigrated journal still needs its own backup. Retain the existing backup, keep
one writer per database and allow sufficient disk space. Do not share active
SQLite/WAL files between devices or treat OneDrive as a consistent database
backup. Never restore over a running database or combine an older backup with
a newer WAL. Git rollback alone does not restore runtime state.

## Completed readiness phase and tests

Frozen typed diagnostics expose `ready`, `warming_up`, `stale`, `unavailable`,
`invalid`, reason codes, coverage counts/windows and data basis. Results include
calendar version/hash and `controls_trading: false`. API location is
`/api/state → market_data.feature_readiness`; final backtest reports include the
same evaluator at their replay watermark. Existing calculations, signals, risk
rules, order logic and aggregate `market.ready` gates remain unchanged.

Calendar coverage is separate from paper hours/account rules. It handles normal
sessions, weekends, daily halts, UTC/DST and reviewed closed/shortened-session
overrides. Shipped regular dates cover 2026; holiday-affected ranges, expiry
Fridays and dates outside the policy remain unverified. Missing/malformed policy
degrades to unavailable diagnostics. Overnight high/low and order book are
explicitly unavailable because their calculations are not implemented.

- Resume baseline: **201 passed, 0 failed, 0 errored, 0 skipped** (7.491 s).
- After migration: **201 passed, 0 failed, 0 errored, 0 skipped** (7.468 s),
  including disposable-fixture provenance population and replay rejection tests.
- Final readiness suite: **228 passed, 0 failed, 0 errored, 0 skipped** (7.865 s).
- `git diff --check` passed. **macOS remains untested.** No authenticated market
  connection or broker orders were used.

An initial test invocation from the Git root failed to import `pilot`; subsequent
runs used the documented `MNQ-Pilot/` cwd. One new EMA expectation was corrected:
the existing historical seed retains only the contiguous bar tail, which can
support a ready EMA even when older session coverage has a gap.

## Changed files and next work

New: `MNQ-Pilot/calendar-coverage.json`, `MNQ-Pilot/pilot/coverage_calendar.py`,
`MNQ-Pilot/pilot/readiness.py`, `MNQ-Pilot/tests/test_readiness.py`,
`docs/FEATURE-READINESS.md`, `docs/RUNTIME-MIGRATION-VERIFICATION.md`.
Updated: `MNQ-Pilot/pilot/market.py`, `MNQ-Pilot/pilot/backfill.py`,
`MNQ-Pilot/pilot/backtest.py`, `MNQ-Pilot/pilot/server.py`,
`MNQ-Pilot/tests/test_server.py`, `docs/CURRENT_ARCHITECTURE.md`,
`docs/MIGRATION_ROADMAP.md`, and this handoff.

Read [FEATURE-READINESS.md](FEATURE-READINESS.md) for exact semantics and sources.
Ready is a coverage assessment, not exact tick reconstruction or permission to
trade. Zero-trade minutes without bars remain indistinguishable from missing
data. Holiday overrides need product-specific review; policy changes require a
new version and restart. Analytical dates keep the existing 18:00 New York
convention, not newly implemented holiday-merged clearing dates. Research source
fingerprints change with diagnostic observers, so adaptive selection may start a
fresh research identity; its selection rules are unchanged.

**Recommended next phase: connection-gap/epoch evidence and robust reconnect
recovery through a shared replayable market-state boundary.** Do not start it
without approval. Readiness-based trading gates require separate authorization
and compatibility validation. L2, agent orchestration, AI research automation
and live execution remain unstarted. Detailed runtime evidence, logs, databases
and backups remain ignored and local.

---

## Archived overnight handoff (superseded by the update above)

The following preserves the prior session's state. Its unmigrated-database and
next-phase statements are historical, not the current status.

Recorded: **2026-09-16 01:27 HST (Pacific/Honolulu, UTC-10)**,
equivalent to **2026-09-16 11:27 UTC**. Development is paused for the night.
Do not begin another implementation phase without a new instruction to resume.

## Checkpoint identity and Git state

- Active local branch: `feat/recording-provenance`.
- Current implementation HEAD at handoff creation:
  `61845a4b42a2d1518b02a1fd0040a4e0455efd2f` (`61845a4`).
- Latest feature: persistent recording provenance, M1 increment 2.
- Origin: `https://github.com/Vincent911S/MNQ-PILOT.git`.
- Repository: [Vincent911S/MNQ-PILOT](https://github.com/Vincent911S/MNQ-PILOT),
  verified **private** through GitHub's API before pushing.
- Upstream: `origin/feat/recording-provenance`, configured by the successful push.
- Remote branch was verified by `git ls-remote` at the exact implementation hash
  above before this document was created.
- Working tree was clean before the push. The only subsequent change in this
  checkpoint is this handoff document, committed separately and pushed to the
  same branch. The final checkpoint HEAD is therefore that documentation commit,
  with `61845a4` as its direct parent. Its exact hash is reported in the session's
  final verification; retrieve it locally with
  `git log -1 --format=%H -- docs/SESSION-HANDOFF.md`.
- Finalization requires a clean working tree, matching local/remote HEADs and
  zero commits ahead/behind upstream. No implementation change is included in
  the handoff commit.

No merge, rebase, history rewrite, force push, branch deletion or new phase is
authorized by this checkpoint. Only `feat/recording-provenance` is pushed.
The implementation commits on its ancestry are preserved; the intermediate
feature-branch names are not separately published by this task.

Other remote references verified before checkpoint publication:

| Reference | Commit |
| --- | --- |
| `main` | `c2f2db92a51c6907cfd21e1be9a7ac7d5699ec3b` |
| `dev/multi-agent-migration` | `b651e2eb0aa80293b32fd9483a7af08dd7a8a3ad` |
| `pre-migration-v0.7` (annotated tag target) | `c2f2db92a51c6907cfd21e1be9a7ac7d5699ec3b` |

These references must remain unchanged during checkpoint publication.

## Completed behavior

- Recording provenance is implemented.
- New recordings retain contract, connection and receipt identity atomically
  with their price/volume/side print rows.
- SQLite migration creates and verifies a consistent backup before adding the
  provenance table. Committed WAL content is included by SQLite's backup API.
- Exports separate known contracts and identify legacy records as unknown.
- Replay rejects mixed or incomplete identities and duplicate/decreasing local
  receipt sequences. Equal-timestamp trades remain valid distinct receipts.
- Trading logic, risk rules and execution behavior are unchanged.
- Existing runtime databases have **not yet been migrated or modified** by this
  development work. Migration is expected on the next Connect using this code.

Earlier completed increments include connection cancellation protection,
contract-aware ingress, validated historical cache reuse and observed-coverage
diagnostics. None establishes complete exchange-session coverage yet.

## Test status

Latest full offline Windows run at implementation commit `61845a4`:

| Result | Count |
| --- | ---: |
| Passed | 201 |
| Failed | 0 |
| Errored | 0 |
| Skipped | 0 |

Elapsed: 7.391 seconds. Command from `MNQ-Pilot/`:
`& ./.venv/Scripts/python.exe -B -m unittest discover -s tests -v`.
The ignored local log is `.local-backups/recording-provenance-tests.log`.
Tests were not rerun merely to publish this documentation-only checkpoint.
No authenticated provider connection or broker orders were used.
**macOS remains untested.**

## Files and documentation

Implementation files in the latest feature (relative to repository root):

- `MNQ-Pilot/pilot/recording.py`
- `MNQ-Pilot/pilot/journal.py`
- `MNQ-Pilot/pilot/server.py`
- `MNQ-Pilot/pilot/backtest_jobs.py`
- `MNQ-Pilot/pilot/feeds.py`
- `MNQ-Pilot/pilot/historical.py`
- `MNQ-Pilot/tests/test_recording_provenance.py`
- `MNQ-Pilot/tests/test_market_data.py`

Read [Recording provenance](RECORDING-PROVENANCE.md) for migration/export details,
[Market-data foundation](MARKET-DATA-FOUNDATION.md) for increment 1,
[Connection cancellation](CONNECTION-CANCELLATION.md),
[Current architecture audit](CURRENT_ARCHITECTURE.md),
[Migration roadmap](MIGRATION_ROADMAP.md), and root [AGENTS.md](../AGENTS.md).
The architecture audit is an explicitly dated snapshot; follow-up implementation
documents supersede the findings they resolve.

## First Connect after resuming

1. Confirm the intended checkout and runtime directory. Keep development in
   offline/paper mode; do not launch the separate Practice runner as a migration
   test. Dashboard Connect is market data plus local paper, not authorization
   to enable broker execution.
2. Stop other app instances/writers using the same database. Avoid concurrent
   Windows/macOS or cloud-sync access to an active SQLite/WAL set. The current
   workspace is in OneDrive; this checkpoint does not relocate its runtime data.
3. Ensure sufficient local disk space and write permission for a full database
   backup under `MNQ-Pilot/data/backups/`. Initial preparation can delay Connect
   while the backup is made and checked; do not repeatedly start competing app
   instances to bypass that delay.
4. The selected shadow journal is prepared before contract discovery/subscription.
   The normal source is `data/shadow.sqlite`; all-hours independent mode uses
   `data/shadow-independent.sqlite`. Other journals are not bulk-migrated.
   Backup names are `<journal>-before-provenance-<uuid>.sqlite`.
5. If backup or migration fails, investigate disk access, space and concurrent
   writers. Do not bypass verification or delete the source database. Keep any
   verified backup and inspect the failure offline before retrying.
6. Preserve the backup after success. Legacy prints remain unknown; successful
   migration does not retroactively determine their contract. Confirm new
   recordings/export metadata on a controlled paper-data session before relying
   on them for research.

For rollback, stop all writers and preserve the current database/WAL/SHM as a
separate recovery set. Test a copy of the backup in a clean separate directory
first. Never overwrite a running database or combine an older backup with newer
WAL files. A pre-migration backup excludes subsequent receipts/account changes;
reconcile those before restoration. Git alone does not back up runtime data.

## Security and publication review

Before the implementation push, status, HEAD, branch, origin and `.gitignore`
were checked. All 93 reachable historical blobs were scanned for excluded
runtime paths and common secret/key patterns; no candidates were found. No
tracked files matched ignore rules, and nothing was staged unexpectedly.
`pilot/credentials.py` is application code, not a credential store. Reviewed
config and paper settings remain tracked; `.env`, keys, credential files,
databases, recordings, logs, caches, backups and local audit scripts stay ignored.
Pattern scanning is not a mathematical guarantee against every possible secret.
No runtime data is included in this checkpoint.

## Deferred work, risks and exact next phase

**Next recommended development phase: calendar-aware coverage and per-feature
readiness.** Begin only after the user resumes development. Preserve existing
strategy calculations and risk gates; define feature requirements and verified
coverage before changing any execution-readiness policy.

Resolve the intended overnight/session/profile conventions and historical
exact-versus-approximate data requirements as needed. Current diagnostics label
session coverage unverified; observed wall-clock gaps can be scheduled closures,
zero-trade intervals or missing data. Candle-based VWAP/profile remain approximate.

Intentionally not started in this handoff: that next implementation phase,
automatic reconnect backfill, provider-level sequencing/book epochs, a unified
replayable market-state boundary, L2/order book, multi-agent decisions, AI research
automation or any trading-logic/risk-policy change.

Other known limitations: connection identity covers an app Connect attempt,
not each internal WebSocket reconnect; app receipt time is not provider receipt
time; imported provenance is not cryptographically authenticated; unknown legacy
research remains possible; cache reuse does not automatically detect revisions
to older provider bars. macOS, real-provider migration behavior and full exchange
calendar readiness remain unverified. No claim of live trading certification is
made by the passing offline suite.

Final Windows suite including Core desk: 1,258 passed / 0 failed / 0 errored / 25 skipped (1,283 total).
Core native tests: 10 passed; existing combined native regression: 96 passed.
macOS remains untested. Trading/broker behavior and account limits unchanged.

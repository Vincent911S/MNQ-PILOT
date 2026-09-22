# M1 live acceptance — September 21, 2026

**Initial attempt (superseded by final acceptance below): M1 NOT YET ACCEPTED.** The prior conditional-development status is
retained, but additional M2 work is paused at the user's request until closeout.

Tested application: `fa1fabe4b224a7eeae14d83bf54643d92ac65949`, branch
`codex/m2-depth-semantics`, Windows Python 3.12.10. Observation date is September
21 HST / September 22 UTC. No trading, risk, order or production source changed.

## Evidence and criteria

Pass required successful historical handoff, visible active-session candles,
controlled automatic socket recovery with a fresh connection identity, and
nonempty matching-code replay parity. Stop on warmup failure, invalid capture,
identity/parity failure or unexpected position. Entries stayed disarmed, adaptive
research disabled, and position/pending order absent at observed checkpoints.
No Practice runner or broker order endpoint was used.

First capture, 03:33:58–03:36:54 UTC:
- Loaded 13,222 historical bars; warmup completed.
- Candles visibly rendered in the browser; consecutive 17:33 historical and
  17:34/17:35/17:36 live HST bars demonstrated the observed handoff. No duplicate
  or missing minute at this seam; this does not prove exchange completeness.
- Replay: 2,765 records, 1,378 applied prints, one epoch, **parity true**.
- Audit: 1,382 stored prints, all complete valid provenance, no structural
  anomalies or local receipt holes. Stored and applied counts differ because
  pre-seam prints are represented by historical candles for engine input.

Second capture, starting approximately 03:40:23 UTC:
- 13,222 historical bars downloaded, then **tail_download validation failed**.
- Feed stopped; the planned socket interruption was never triggered.
- Live-only fallback replay: 845 records, 420 applied prints, one epoch,
  **parity true**. This does not validate successful historical recovery.
- Combined journal: 1,802 prints, two manually initiated connection identities,
  all valid provenance, zero reported structural anomalies. Two manual sessions
  do not establish automatic reconnect correctness.

The exact validation rejection is **unknown**: the current sanitized diagnostic
retains only stage and error category. Inspection found several possible ValueError
paths in historical retrieval, including an empty completed-minute response.
Provider publication timing is a hypothesis, not a confirmed root cause.

## Preserved local artifacts

Isolated application directory (not committed):
`C:\Users\vince\AppData\Local\Temp\MNQ-Pilot-M1-acceptance-20260921-173149-a66c82\MNQ-Pilot`

Under its `data/`: `initial-live.mnq-replay.json`,
`initial-live-replay-result.json`, `initial-live-audit.json`,
`live-state-before-stop.json`, `reconnect-precheck-failed.mnq-replay.json`,
`reconnect-precheck-failed-replay-result.json`,
`reconnect-precheck-failed-audit.json`, `reconnect-precheck-failed-state.json`,
and `shadow-independent.sqlite`. Original production databases/backups untouched.

Bundle SHA-256:
- Initial: `0cbb4d0c54214f866267560cffa474e93b44e8283cbba8a381053a8184e9400f`
- Failed warmup: `e031bebeaadc69e689957ebcf90dcf989c4d41c88c92128be1fad6f05aff6ba4`

An isolated launcher-only watcher was prepared to close this application's
WebSocket once, leaving stop_event clear for normal automatic recovery. Its
request marker was never created. No production code contains this harness.
The isolated feed is stopped; the launcher may remain open. Preserve artifacts.

## Tests and accepted limitations

Matching application code: **389 passed / 0 failed / 0 errored / 0 skipped**
locally on Windows and in each of four Windows/macOS Python 3.11/3.12 CI jobs:
[exact-code CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35665268124).
Only documentation changed after that test checkpoint. No authenticated macOS
validation was performed.

The user explicitly accepted, for bounded M1 closeout if live gates pass:
unknown holiday/expiry schedules remain unavailable; automatic provider-cache
revision refresh and shared-client quota coordination are follow-up work;
readiness stays diagnostic and does not alter trading rules. This acceptance
does not waive warmup or reconnect verification.

## Next required work

Astra Medium: diagnose the intermittent tail validation rejection with bounded,
secret-free reason evidence. Preserve strict historical validation and the seam;
do not bypass validation or substitute fabricated bars. If needed, make the
smallest infrastructure correction, add regression tests and rerun the suite.
Then repeat controlled socket recovery and matching-code multi-epoch replay.
Do not mark M1 accepted or continue M2 until the remaining gate passes explicitly.

## Warmup fix prepared — September 21 HST

The diagnostic rerun pinpointed the failure: a fixed tail request started at
`2026-09-22T03:50:00.002531Z` for `[03:49,03:50)` and produced only a CSV header.
The exception came from `inspect_dataset` rejecting zero rows, not the future
range check or malformed OHLC. This occurred during automatic recovery after
an isolated socket interruption at `03:49:30.384306Z`; a new acknowledged epoch
was established at `03:49:36.019581Z`. Recovery then failed at the empty tail.
Provider completed-bar publication lag is consistent with this observation;
post-fix real-provider retries still need verification.

The infrastructure correction adds a typed empty-dataset error and retries
only the fixed one-minute tail: at most five attempts, two-second cancellable
waits, each charged to the existing request/row budget. Other validation and
transport failures are not retried. An exhausted empty result remains a failure
with the sanitized reason `empty_completed_history`. The seam, partial-bar
exclusion, trading calculations, risk rules and execution are unchanged.

Windows Python 3.12.10 full offline suite: **397 passed / 0 failed / 0 errored /
0 skipped**, 11.420 seconds, including eight new tests. The first sandboxed
attempt was blocked by Windows temporary-directory permissions; the complete
rerun outside that sandbox passed with the offline network guard enabled.
Updated-code macOS CI and live acceptance remain pending at this checkpoint.

Changed application/test files: `pilot/historical.py`, `pilot/server.py`,
`tests/test_history_tail.py`, `tests/test_history_startup.py` (under MNQ-Pilot).
Next: fresh isolated runtime with this fix, successful startup and automatic
reconnect, then matching-code multi-epoch replay and provenance audit. M1 is
not yet accepted. Preserve all earlier captures; do not use changed code to
replay a bundle that requires its original code digest.

## Final acceptance — September 21, 23:50 HST / September 22, 09:50 UTC

**M1 ACCEPTED WITH DOCUMENTED LIMITATIONS.** The user's bounded calendar/cache
scope acceptance and all remaining controlled live gates are now satisfied.
This supersedes the earlier failed-attempt conclusions above.

Exact tested code: `a69164ed9a2c4f6910304d38716f0edb4ec6ea08`.
Windows Python 3.12.10, MNQZ6 / `CON.F.US.MNQ.Z26`, entries disarmed, adaptive
research disabled, no position/pending order. The isolated socket-only harness
leaves the production reconnect loop and stop flag unchanged. No Practice or
broker order action occurred. Original runtime databases/backups untouched.

- Initial historical tail was empty at 09:48:00.196330 UTC; its bounded retry
  succeeded. Handoff applied at 09:48:03.369992 with fixed seam 09:48:00.
- Isolated socket interrupted at 09:48:31.118802. The application recorded GAP,
  a new acknowledged epoch and DATA_RESUME, remaining disarmed.
- Recovery tail was empty at 09:49:00.015153; retry succeeded. Handoff applied
  at 09:49:03.153116 with fixed seam 09:49:00. Both contexts contain 13,294
  uniquely timestamped historical bars. This directly verifies the publication
  timing failure and recovery on two real requests.
- Recovered candles visibly rendered; final chart shows consecutive 23:47 and
  23:48 historical bars, then 23:49 and 23:50 live bars HST. No duplicate/gap at
  the inspected seam; intentional socket loss is explicitly recorded.
- Final bundle: **1,398 records, 566 applied prints, 2 epochs, parity true**.
  Includes 822 receipts, two historical contexts and one gap reset. Applied-input
  parity is not a claim of complete exchange delivery or strategy profitability.
- Journal: **822 prints**, 319 first-epoch and 503 second-epoch; all complete valid
  provenance, zero structural anomalies or local receipt holes. SQLite integrity
  is `ok`, foreign-key check empty. Stored/applied differences reflect warmup and
  historical summarization, not dropped database records.
- Exact-code CI: **397 passed / 0 failed / 0 errored / 0 skipped in each of four
  Windows/macOS Python 3.11/3.12 jobs**, plus the same Windows local result.
  [CI run](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35684802704).
  Authenticated macOS operation remains untested.

Connection identities: `76bdcbf794e36b9e6ce07bfd6b0b5dfd` then
`72de335a8581a0d815a64b6148984db0`. Recorded interval:
09:47:43.362269–09:50:25.668358 UTC (receipt times).

Final isolated application:
`C:\Users\vince\AppData\Local\Temp\MNQ-Pilot-M1-tail-fix-56h19jfj\MNQ-Pilot`.
Its `data/` preserves `m1-final.mnq-replay.json`, `m1-final-replay-result.json`,
`m1-final-audit.json`, `before-reconnect.json`, `final-live-state.json`,
`socket-interruption-result.json`, `warmup-diagnostic.jsonl`, and
`shadow-independent.sqlite`. Bundle SHA-256:
`5ceef2468c58180e4ebbfb642948b8e2b88c0472af7ba541ed9b8d3a89f47444`.
The feed was stopped before export. The launcher may be closed; keep artifacts.

Accepted limitations remain: unknown holiday/expiry intervals unavailable;
provider cache revision refresh and shared-client quota coordination deferred;
readiness diagnostic only; OHLC-derived profiles approximate. Bounded retry
exhaustion still fails safely. No live-trading certification is implied.
No merge, runtime-data push, strategy/risk/order change or further M2 increment.
Next proposed work is M2 provider depth quantity/bootstrap/recovery validation;
Astra Medium is recommended. Wait for the user's next-increment approval.

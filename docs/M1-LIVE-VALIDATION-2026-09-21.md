# M1 live acceptance — September 21, 2026

**Conclusion: M1 NOT YET ACCEPTED.** The prior conditional-development status is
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

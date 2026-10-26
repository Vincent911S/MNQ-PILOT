# Collector reliability review - October 25, 2026

## Result and limits

Offline reliability hardening is complete; the real provider FeedError cause
remains unknown. Do not call this an all-errors fix, a comprehensive security
certification, a completed real capture or shadow/Practice acceptance.
The original capture omitted the failing event and precise exception. Its
50,807 receipts still match SHA256
920e4fdceb40b4f82af3248d6c63eaeec20eeed80eecce38a523843a52450e51.
It remains excluded. Cohort stays 5/15; no campaign was rerun.

## Confirmed defects fixed

- Generic FeedError erased the local failure reason. Final reports now retain
  allowlisted codes, stage, module/line, safe subscription/server-close flags,
  and actual availability offset for clock failures. Unknown exception/provider
  prose is never persisted. Raw credentials/messages are not diagnostic artifacts.
- History-worker cleanup failure could skip socket cleanup, credential clearing
  and FINAL publication. Cleanup stages now run independently, retaining the
  primary failure plus both cleanup failures. Storage failure can still prevent
  FINAL from being written; such an archive must remain incomplete.
- A duration-limited stop with an unfinished transport message could be labeled
  normal. It now fails explicitly; the complete written prefix remains retained.
- Legacy bounded recording had an event cap but no matching reader byte cap/free
  space guard. It now checks the existing 512 MiB reader limit before a batch
  and the shared 2 GiB disk reserve at least once per second. Continuous recording
  retains its existing ChunkWriter bounds. These stops are not successful captures.

## Reviewed boundaries

Connection/ack/heartbeat, quote/trade/depth parsing, actual availability clocks,
message boundaries, bounded storage, cleanup, eligibility audit, and native
shadow/replay protections were inspected or regression-tested. MarketOnlyClient
continues to reject account/order routes in both call and transport methods.
No retry/reconnect, stale fills, fabricated timestamps, wider freshness bounds,
new model dispatch, entry window resets or broker orders were introduced.
The historical source-integrity error and pending real full-composite lifecycle
are separate unresolved gates, not solved by collector hardening.

## Verification

Windows full suite: 1,247 passed, 0 failed, 0 errored, 24 skipped (1,271 total).
Native combined suite: 96 passed, 0 failed, 0 errored, 0 skipped.
Nine new collector tests cover mocked normal duration, safe server-close evidence,
parser faults, unknown payload redaction, primary plus cleanup faults, partial
frames, future-time bounds, disk and byte limits. Mocked elapsed duration is not
30 minutes of real-provider evidence. macOS has not been tested in this review.
Logs: reports/capture-reliability-{full,native}-20261026.log.

## Simplification assessment and recommendation

The standalone collector already excludes Kronos, Qwen and Nautilus inference;
those components did not cause this collector FeedError. Keep this boundary.
Kronos forecasts, Qwen contextual assessments and Nautilus execution simulation
have distinct roles; they are not three interchangeable analysts.
However combined_shadow.finish requires a completed Qwen cycle even for the
Kronos-only and flow ablations. This is a shared dependency and experimental
interpretation limitation. Removing it requires an explicitly versioned research
protocol; it was not changed during this infrastructure fix.

There are 27 research/Practice launchers. Several are useful diagnostic or legacy
entry points, but the default user workflow should expose only capture, dashboard
and the selected validation mode. Archive/hide advanced entry points only through
a reviewed UI/launcher cleanup; do not delete evidence or silently change modes.
Recommended stabilization sequence: one standalone completed capture, integrity
and eligibility audit, deterministic replay, then one approved shadow lifecycle.
Freeze new features; keep multi-variant ablations, continuous debate and discovery
out of the critical acceptance path where the approved protocol permits. Do not
change composite acceptance or enable Practice just to make a simpler test pass.

## Live check

Use a NEW 30-minute market-only capture and preserve the failed run. Pass criteria:
normal duration completion, subscriptions acknowledged, no failure/cleanup faults,
matching record count/hash, identity/chronology and trade-volume audit passing,
and eligible labels under existing campaign criteria. A diagnostic fault is a
failed check, even if many valid records were collected. No automatic restart.
After local credentials, inspect FINAL and the allowlisted code before deciding
whether a specific parser/clock/transport change is justified. Never infer the
old failure's cause merely because a subsequent capture succeeds.

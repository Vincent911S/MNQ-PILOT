# M1 increment: versioned applied-input replay bundles

Implemented on `codex/replay-bundles`, based on checkpoint
`6d1a7b2bc7a2bbac0c5819441d3f883c44ba684a`. This continues M1's shared-state and
replay acceptance work in [the roadmap](MIGRATION_ROADMAP.md). It does not begin
order-flow agents, AI orchestration or broker execution.

## What is captured

Opt-in capture observes the existing dashboard paper engine. It does not submit
orders or substitute a replay implementation for the live strategy. Captures
begin on the next Connect, after contract selection, with a fresh, flat,
disarmed engine. Restored account counters/balances are retained; a recovered
open position cannot start a v1 capture.

The self-contained JSON envelope has `payload` and a SHA-256 checksum. Its v1
header identifies format/provider/contract, UTC creation time, effective paper
configuration, initial account state, units, calendar policy and executable code
digest. Source digest normalizes CRLF/LF for cross-platform checkout identity.
Checksums detect corruption; they are not signatures or proof of authenticity.

Ordered typed records retain:

- Socket epochs and gap evidence, including same-socket interruptions.
- Contract/connection/receipt sequence, receive time and event time for receipts
  accepted by the current ingress generation, including later stale rejections.
- Exactly which receipt reached the engine and the effective arm/halt/data-pause
  controls, adaptive profile and strategy selection at that point.
- Historical OHLCV rows, contract/epoch, completed-minute seam and application
  time; warmup, fallback and market resets. Candle VWAP/profile remains approximate.
- Arm, pause, halt, manual/scheduled paper flatten and Stop boundaries.

The live code still makes freshness, cancellation, recovery and adaptive-selection
decisions. Offline replay consumes their recorded applied results; it does not
rerun the transport clock or the asynchronous adaptive researcher. State-changing
session/risk-settings requests invalidate the capture; v1 does not guess how to
translate a changed configuration mid-session.

## Offline replay and parity

Replay uses the existing `Engine`, shared market reset, `prepare_history` /
`seed_market`, OHLCV validator and readiness evaluator. No duplicate signal,
feature, sizing or fill formulas were added. Each replay uses an explicitly closed
in-memory journal and never opens a broker or the source runtime database.

The loader rejects unsupported versions, code drift, corrupt checksums, missing
or reordered records, mixed contract/epoch identities, noncontiguous receipt
sequences, duplicate/obsolete applied receipts, incomplete lifecycle evidence,
invalid historical prices/order flow, future historical handoffs and prints
overlapping a seeded historical interval. The embedded calendar is used even if
the installation's current policy differs. Receipt sequences remain local order,
not proof of complete provider delivery.

Final comparison covers market features, readiness, account/position/pending
state, full decision contents and trade economics. Only allocated UUID fields
(`id`, `decision_id`) and source labels are normalized. A mismatch produces
`parity: false`; the CLI exits unsuccessfully. Replay does not add an artificial
end-of-run flatten. An open position at an internal Stop remains open in the
comparison. This certifies the tested applied-input paths, not universal live
equivalence, provider completeness or trading profitability.

## Using the tools

Capture is **off by default**, memory-only, and intended for bounded diagnostic
sessions. It is controlled through the local API; no dashboard button was added.
With the feed stopped, use the existing local session-token mechanism to POST
`{"enabled":true}` to `/api/replay-capture`. This enables capture on the next
Connect without connecting or arming the application itself. It is not persisted
across application restarts. POST `{"enabled":false}` while stopped to disable
future captures. The endpoint retains the existing local-origin/token checks.

After the normal Stop and worker drain, GET `/api/replay-bundle` and save the
response under `MNQ-Pilot/data/` with a `.mnq-replay.json` suffix. Download it
**before another Connect, source change or application restart**: a new source
discards the previous in-memory capture. `/api/state` reports requested capture
state, record count and invalidation reason under `market_data.replay_capture`.

Run from `MNQ-Pilot/`, using the platform's configured Python environment:

```text
python -B -m pilot.cli replay-bundle data/session.mnq-replay.json --output data/replay-result.json
```

The output must be a new path; existing reports are never overwritten. The CLI
reports parity and record/epoch counts; the optional report contains the detailed
outcome. Bundle replay needs no credentials or active application server.

Limits are 50,000 total records, 16 MiB of encoded capture input and 32 MiB for
the complete envelope. A print typically uses receipt and application records.
This is not an all-day market recorder. On overflow or serialization failure,
capture becomes invalid and export is refused; ordinary trading continues.
Stop freezes the final outcome. No background disk writer, storage migration,
database rewrite or restoration is performed by capture.

## Legacy CLI compatibility

`replay` continues accepting CSV, but now uses the same receipt-aware reader and
gap reset as dashboard tick backtests. It resets at short epoch changes and time
gaps instead of carrying stale features across them. Such CSV replay results can
differ from the older CLI; this is an explicit continuity correction, not a
strategy change. CSV cannot establish historical-context/control parity.

`export-ticks` opens its source read-only, preserves provenance columns and refuses
to silently merge multiple identities. Use `--contract` with the exact recorded
ID, or use the dashboard's existing split export. Unknown legacy data stays
unknown. Output must be a new file. CLI journals now close explicitly, including
failure paths. Existing CSV recordings cannot be upgraded into complete bundles
because their missing historical/control evidence cannot be reconstructed safely.

## Evidence and limitations

Final Windows Python 3.12.10 suite: **266 passed, 0 failed, 0 errored, 0 skipped**
(8.459 s), up from the 245-test checkpoint. `git diff --check` passes.
**macOS remains untested.** No authenticated provider connection was made.

The synthetic golden was generated independently from the previous committed
`server.py` (`6d1a7b2`) using its unchanged strategy/engine implementation. It
contains four decisions (three blocked, one filled), one completed trade and
102.0 synthetic net, plus a full normalized-outcome digest. Both the instrumented
live-app path and offline replay match it. The fixture is regression evidence,
not an expectancy estimate. Other tests cover successful history, failure/fallback,
same-socket gaps, reconnect receipt watermarks, open-position reconnects, capture
opt-in, limits, malformed bundles, CLI exports and local API authorization.

The first targeted run intentionally preceded creation of the pinned golden file
and failed only for that missing fixture. The independently characterized fixture
then passed; no strategy expectation was changed to make the suite pass.

The existing all-hours runtime database and retained pre-migration backup were
verified read-only again: integrity OK, all original row counts and hashes
unchanged, and SQLite `user_version` still 0. Counts remain 735,026 prints,
27 trades, 2 state rows, 138 events and 80 decisions. Exact paths remain in
[RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md).

Remaining acceptance work includes a broader golden matrix across DST, session
rollover and calendar exceptions; adaptive-selection transition coverage; offline
Windows/macOS CI; and controlled provider reconnect observation. Capture does
not record the adaptive worker's internal experiment history, raw socket frames,
provider acknowledgement semantics or full-depth data. The unverified holiday
calendar dates and bounded 14-day history lookback remain as previously documented.

**Recommended next increment:** M1 acceptance hardening with calendar/session/DST
and adaptive-transition replay fixtures, plus offline Windows/macOS CI. Review
the evidence before moving to M2. Do not start automatically.

## Exact files changed

- `.gitignore`
- `MNQ-Pilot/pilot/replay_bundle.py` (new)
- `MNQ-Pilot/pilot/server.py`
- `MNQ-Pilot/pilot/historical.py`
- `MNQ-Pilot/pilot/cli.py`
- `MNQ-Pilot/tests/test_replay_bundle.py` (new)
- `MNQ-Pilot/tests/test_server.py`
- `MNQ-Pilot/tests/fixtures/replay-golden.json` (new, synthetic)
- `MNQ-Pilot/tests/fixtures/README.md` (new)
- `docs/REPLAY-BUNDLES.md` (new)
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

Signals, parameters, risk rules and live order logic were not changed. No new
dependencies, broker access, merges or live activation are part of this increment.

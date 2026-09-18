# M1 increment: reconnect evidence and historical recovery

Superseded detail: [M1 closeout](M1-CLOSEOUT.md) now requires a successful
matching subscription completion before publishing an epoch or forwarding
buffered trades. The request-time epoch description below records this earlier
increment and is no longer the current transport behavior.

Implemented 2026-09-16 on `codex/reconnect-recovery`, from readiness checkpoint
`1de41fe6117a6fd395d87a099049efda7f595d59`. This is a bounded continuation of
M1 in [the roadmap](MIGRATION_ROADMAP.md), not completion of every M1 gate.

## Transport identity and evidence

`TradeStream` reports a new local epoch after each successful handshake and
subscription request, before delivering that socket's prints. This is **not**
subscription acknowledgement or proof of uninterrupted provider delivery.
Its optional callback preserves the separate Practice runner's existing API.

The dashboard assigns a fresh `connection_id` per epoch and restarts the local
receipt sequence at 1. Existing atomic print/provenance writes retain that
identity; no provenance schema change is required. Equal-time trades remain
distinct receipts. These numbers are not provider sequences or exchange trade IDs.

Frozen `StreamEvidence` records contract, epoch, UTC observation time, last
local receipt sequence, kind, reason and schema version. Epoch starts, gaps and
local stops are written to the existing `events` table as `market_stream`.
Repeated reports during one gap are coalesced; a stop during an already recorded
gap does not add another boundary. API `market_data.stream_evidence` exposes the
latest record; `history_recovery_pending` exposes deferred recovery.
`last_sequence` counts callback receipts, including any rejected for freshness.

## Recovery and ownership

- Warmup starts after the subscription request. Every socket epoch retries the
  existing cache/download/completed-minute handoff. Existing 14-day retrieval,
  coverage diagnostics and approximate candle feature calculations remain intact.
- Each history attempt owns a cancellation event. Disconnect, replacement epoch
  and Stop invalidate it. Obsolete progress, success or failure cannot publish
  into the new epoch. Cancellation interrupts the seam wait; an outstanding REST
  call still relies on its existing transport timeout before returning.
- Only one history worker runs at a time. A new attempt waits for its predecessor
  to drain and starts on a subsequent valid print, avoiding overlapping downloads.
- A flat account stays disarmed during recovery, including the worker-drain
  interval. The Arm action refuses pending recovery. The user must explicitly
  arm after warmup. This extends the existing startup guard to reconnects;
  reconnects no longer simply resume entry eligibility after live-only warmup.
- An open paper position continues receiving current prints through its existing
  management path. History is deferred until flat, then retried on a subsequent
  valid print. No historical candles are sent through position management.
- History failure falls back to observed live data. The existing 10-second,
  five-print data-pause recovery rule remains; historical success does not bypass
  it. Readiness remains diagnostic and does not introduce strategy gates.
- Invalidated handoff buffers are discarded from feature construction, while
  already recorded receipts remain in the journal. No runtime records are deleted.

## Shared market reconstruction and replay

`pilot/market_state.py` provides a shared reset operation that preserves the last
mark and leaves position ownership untouched. Live pause and tick/bar backtest
gap handling use it. The deterministic historical handoff validates the seam
and chronological live buffer, reuses `backfill.seed_market`, then returns only
prints at or after the seam. No duplicate feature implementation is introduced.

`feeds.read_events` retains typed receipt provenance. `read_csv` remains the
validated Print-only compatibility adapter. Reappearing obsolete epochs are
rejected. Dashboard tick backtests now reset features/cancel pending entries
and label open positions gap-affected on a receipt epoch change, even when trade
timestamps are equal or less than the stale threshold apart. Existing anonymous
CSV and candle time-gap rules remain unchanged. Backtest source fingerprints
include the new boundary and reader code. Results crossing previously ignored
short reconnects can therefore differ; this is a data-continuity correction.

## Verification

Windows Python 3.12.10: **245 passed, 0 failed, 0 errored, 0 skipped** in 7.652 s.
17 added tests cover socket reconnect ordering/cleanup; persisted receipt resets;
obsolete receipt rejection; blocked history cancellation and deferred retry;
arming protection; open-position delivery; successful cache-assisted reseeding;
seam validation; feature reconstruction; and short-epoch replay gaps.

The initial existing-suite run needed fake transport signature and fake wait
updates for the new callback/cancellation owner. A new reconnect fixture initially
returned bars outside requested cache-fill ranges; correcting it to honor the
requested interval resolved that test failure. No cleanup errors were suppressed.

All tests use synthetic inputs, fake transports and disposable journals. No
authenticated connection or broker order was attempted. **macOS remains untested.**
`git diff --check` passed. No dependency, launcher, calendar or risk-config changes.

The selected runtime database and preserved pre-migration backup were opened
read-only afterward. Both pass integrity checks, and all original ordered-row
hashes still match the prior verification: prints 735,026; trades 27; state 2;
events 138; decisions 80. See [exact paths and migration details](RUNTIME-MIGRATION-VERIFICATION.md).
No additional runtime migration or rewrite occurred.

## Limits and next recommended increment

This does not certify complete live/replay decision equivalence. The ordinary
tick export preserves epoch identities but not the complete journal gap timeline,
warm-start context, disarm actions or recovery timing. Same-epoch pauses and old
recordings whose reconnects shared one identity cannot always be reconstructed
from CSV. Legacy CLI replay/export still uses the Print-only compatibility path.
It must not be described as a faithful replay of a live application's lifecycle.

Next recommended M1 increment: **a versioned replay bundle carrying historical
context, contract/epoch/gap evidence and recovery boundaries, plus golden
live/offline feature and decision parity fixtures**. Bring the legacy CLI onto
that boundary explicitly, with compatibility tests. Do not move to M2/L2 or
agent orchestration before the remaining acceptance evidence is reviewed.
Provider acknowledgement/sequence semantics, production reconnect observation,
calendar holiday completeness, bounded longer lookbacks and macOS CI remain
unverified/outstanding. No claims of complete provider delivery or strategy edge.

## Changed files

- `MNQ-Pilot/pilot/market_state.py` (new)
- `MNQ-Pilot/pilot/projectx.py`
- `MNQ-Pilot/pilot/server.py`
- `MNQ-Pilot/pilot/feeds.py`
- `MNQ-Pilot/pilot/backtest.py`
- `MNQ-Pilot/tests/test_reconnect.py` (new)
- `MNQ-Pilot/tests/test_connection_lifecycle.py`
- `MNQ-Pilot/tests/test_history_startup.py`
- `docs/RECONNECT-RECOVERY.md` (new)
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

Signal generation, feature formulas, strategy parameters, risk rules and order
execution modules are unchanged. Changes affect data recovery, its entry-arm
guard and replay handling of recorded data discontinuities only.

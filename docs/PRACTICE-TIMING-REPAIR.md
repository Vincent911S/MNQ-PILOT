# Practice v14 quote and event-clock repair

October 7, 2026 HST. User authorizes repair of the overnight failures and review
of nearby failure paths before resuming bounded Practice testing. Source baseline
is 3e20326 on codex/practice-strategy-desk. No architecture phase, strategy
promotion or funded/live activation is included.

## Implemented behavior

- An untimed GatewayQuote may be ignored only if every present BBO side is a
  valid tick-aligned price equal to the already-known side. Its diagnostic is
  retained as UNCHANGED_UNTIMED_QUOTE_IGNORED. No price, event time, receipt age
  or trade changes. Unknown/changed/invalid untimed prices and explicitly invalid
  timestamps still fail. lastUpdated never substitutes for event time.
- The single market consumer holds at most one future-dated event outside the
  existing bounded FIFO. It waits until both original event/receipt timestamps
  are no later than the local clock before building bars or evaluating signals.
  The maximum lead and monotonic wait are one second; excessive drift/stalls
  halt. The normal two-second receipt/signal freshness checks remain intact.
  Account reads, protection management, session checks and stop checks continue
  while waiting. Pending identity and wait count appear in saved state/FINAL.
- This buffers market events, not rejected or suppressed trade signals. Original
  identities/timestamps, FIFO ordering, shared feature/signal functions, whole
  opposing-signal batches and fixed team priority remain intact. No historical
  catch-up entries, future-dated orders or retry queue are introduced.
- Entry rejections now have fixed specific reason labels rather than a generic
  risk/session/freshness label. Arbitrary exception prose is not recorded.
- Normal quote/age drift during the last pre-intent plan check rejects the setup
  and continues scanning. Existing exposure, unexplained account changes and
  errors after intent/ownership still halt. No mutation or consumed attempt is
  fabricated for the rejected pre-intent setup.

Policy code version is v14; approved limits, counters, stop/target geometry,
sizing, serialization and standard/overnight envelopes are unchanged. Old run
policies/evidence remain valid. Future market-event availability changes only
the isolated Practice scheduling boundary; forward/backtest calculations were
not rewritten. Provider certification is not implied.

## Review and verification

Reviewed adjacent ownership, active-position management, warm-start, sequential
account reads, pre-intent validation, native protection and normal-close return
to scanning. Existing tests retain uncertainty stops and multiple completed
trade cycles. This is a targeted review, not a guarantee against every provider
failure or a claim that a valid setup must occur tonight.

956 full Windows Python tests passed, zero failed/errored/skipped; Practice subset
275 passed. The initial sandboxed focused attempt failed on Windows temporary
filesystem permissions; normal-host focused/full runs passed without suppressing
cleanup failures. macOS was not tested. Frontend unchanged; prior JS result is
47 passes, not a new run.

New regressions cover unchanged/unknown/changed/invalid quote patches, stale-age
preservation, subsequent normal updates, the three observed clock leads, FIFO
release without identity rewriting, no early dispatch, opposing batches,
bounded clock-stall failure, stop/fault/uncertainty suppression, stale receipt
rejection, safe diagnostic labels and pre-intent quote drift without an order.

Replayed all twelve retained quote observations from the failing tail: the former
fatal update is now an unchanged no-op and leaves its prior timestamps intact.
Replayed all 9,336 post-bootstrap retained trade receipts through the clock gate
with 50 ms simulated owner-loop polling: exact FIFO identities preserved, no
early processing, every processed local age within two seconds, peak queue 96.
Input bytes/hash are unchanged. This is scheduling replay, not a counterfactual
fill/P&L test or new independent strategy evidence.

## Provider validation and next action

No active executor or retained account reservation was found before editing.
All 19 retained runs verify. Original approval was archived and a new v14
manifest disarmed. The configured calendar accepts the current session.
The ten-minute read-only overnight preview completed at 23:20 HST on October 7
with expected DURATION_LIMIT, no feed fault/coverage reset, flat final exposure
and unchanged balance. It seeded 90 minutes, recorded 7,002 receipts including
626 bootstrap receipts, and completed 196 account readbacks. All 6,376 live-phase
receipts were processed no earlier than their event/receipt times; maximum local
age was 0.105672 seconds. The owner performed 771 bounded clock waits.

One Channel10 short passed selection/plan validation: 10 MNQ, 8.5-point stop,
17-point target, planned cost-inclusive risk 207.20 and planned net target 327.80.
No orders were sent. Preview skips execution dispatch: the latest completed
account read was 2.86 seconds old at selection, so this does not establish that
the same setup would pass the separate fresh-account/no-readback-pending gate.
No signal is queued to wait for that gate. No actual fill or sustained broker
management claim is made.

Source hashes and baseline were verified against the preview. Prior manifest
was archived; reviewed startup approval expires October 8 at 00:06:07 HST.
The execution launcher is open for local credentials/confirmation and mandatory
fresh matching preflights. Current-session attempts/losses are zero by preserved
trading-day history, cumulative net +455.60. After local confirmation, execution
was verified running/observing at 23:37 HST October 7 with 90 minutes seeded and
entry permission enabled. Full-trade management remains unverified.
Inspect saved results directly, without asking the user to relay routine status.

Before actual execution, require successful current account reconciliation,
market/warm-start/freshness evidence, exact source/baseline approval and existing
local console consent. Trading-day counters derive from preserved history;
do not copy prior-session counts or reset historical outcomes. No automatic
restart. Continuous real-provider full-trade management remains unverified.

## Files

- MNQ-Pilot/pilot/practice_smoke_feed.py
- MNQ-Pilot/pilot/practice_candidate.py
- MNQ-Pilot/pilot/practice_entry_diagnostics.py
- MNQ-Pilot/pilot/practice_policy.py
- MNQ-Pilot/tests/test_practice_metadata_quote.py
- MNQ-Pilot/tests/test_practice_event_clock.py
- docs/SESSION-HANDOFF.md
- docs/CURRENT_ARCHITECTURE.md
- docs/MIGRATION_ROADMAP.md
- this report

# Continuous market-data and native shadow observation

Approved October 13, 2026. Branch `codex/tradingagents-supervisor`, following
`4f6174e`. This extends the research collector and simulator; it does not arm
Practice or change existing strategy thresholds, risk limits or broker behavior.

## Operation

1. Start `MNQ-Pilot/Start-Continuous-Shadow.cmd` in the optional learned environment.
   It verifies native Nautilus and pinned Kronos/Qwen assets and starts one serial
   advisory worker with a separate deterministic receipt-driven SIM owner.
2. Start `MNQ-Pilot/Collect-Continuous-Research.cmd`, close competing Topstep
   sessions and enter credentials locally. This client permits market/history
   routes only; no accounts or orders. Initial history and completed-startup
   candle repair retain the existing availability and provenance requirements.
3. Open the read-only Research Desk at http://127.0.0.1:18772/ using
   `MNQ-Pilot/Open-Research-Desk.cmd` if needed. The combined panel shows current
   native positions, marked trade net including assumed entry/exit fees, settled
   net and attempts. Stale/stopped values say retained, not updating.
4. Ctrl+C in the collector requests an operator stop. A clean completed prefix
   seals normally; interrupted writes/count/hash mismatches remain incomplete.
   `Stop-Automatic-Research.cmd` stops observation. Neither action sends orders.

Legacy 30-minute collector and post-run replay commands remain available.

### Startup history publication repair (October 13)

Bridge v2 replaces the single request with at most four fixed-range requests,
scheduled 2, 10, 30 and 60 seconds after the startup minute closes. Only empty
or validated-but-incomplete responses qualify for another attempt. Invalid data,
transport/authentication failures, cancellation and session changes stop repair.
Each attempt has its own CSV and sanitized metadata; failed evidence is retained.
The canonical successful sidecar is created only after full interval validation.
Readers verify attempt hashes and use the final actual availability time, never
the historical candle's close time. Existing v1 sidecars remain readable.

The active October 13 collector predates this fix and has no history-request
control channel. It was left recording; its original failed bridge is unchanged.
The shadow observer was stopped before code changes, preserving its zero-entry
accounts and original risk window. Loading new code needs a future controlled
launch, not a competing login, hot injection or silent risk-clock reset. Live
provider recovery has not yet been demonstrated with v2.

## Recording ownership and limits

After the user approved a controlled restart, the old capture sealed normally and
the new v2 capture recovered its startup minute. For this explicit restart only,
`research_live --start --continuous-shadow --continue-empty-shadow <prior-run>`
can inherit a verified stopped zero-entry shadow's original entry-window clock.
It rejects traded, open, uncertain, changed-policy, changed-evidence and other-session
accounts. The new experiment hashes its predecessor evidence; native live and
offline replay use the same inherited deadline. This is not general account or
position recovery. It does not grant new attempts, losses, risk or trading time.

October 13 explicit recovery approval adds `--recover-empty-stale-source` only
with `--start --continuous-shadow --continue-empty-shadow <prior-run>`. This
permits SOURCE_STALE as an additional retained stop reason, with all existing
zero-entry/uncensored/flat checks and same-session limits. Other fault reasons
still reject. A new recording is a separate segment, not reconstructed continuity;
prior files/final reasons remain untouched. The old deadline is inherited even
when already expired, so observation may resume without renewed entry permission.

One socket, connection identity, local sequences, logical run and continuous
digest survive file rotation. Complete transport-message batches rotate at
64 MiB or 30 minutes. Published manifests point only to fsynced complete prefixes.
Closed chunks have immutable lengths/digests; readers reject reordering, truncation,
changed closed files, changed prior prefixes, symlinks and mixed legacy/rotated
storage. Physical unpublished tails are preserved, never trimmed into success.

The collector defaults to a maximum 24 hours or the current futures-session
boundary, 20 million receipts, 8 GiB total and at least 2 GiB free disk reserve.
There is no automatic deletion or reconnect. Subscription, heartbeat, storage or
identity faults stop collection and preserve evidence. This is continuous within
one healthy bounded session, not unattended 24/7 recovery certification.
Clean rotations do not cause a new warmup, history fetch, connection or account.

The logical reader preserves global byte offsets and prefix hashes across chunks.
Existing legacy files remain readable. Each projection retains its 8 MiB read
budget; long native replay streams batches instead of loading a session into RAM.
Research audit/export/campaign adapters consume the same logical stream and
verify final count/hash/seal before acceptance. Corpus/dataset budgets, distinct
session counting, holdouts and 15-session requirements remain unchanged. Multiple
chunks within one futures session do not add independent sessions.

## Native simulation and causal decisions

October 20 timing repair: shared `shadow-quote-gap-v1` classifies side ages over
the unchanged two-second bound as explicit price-free gap markers. The same
classifier feeds ongoing simulation and finalized replay. Valid prefixes are
applied before each marker, preserving exposure at the actual boundary. No native
quote/fill is generated from a marker. Fresh quotes resume flat accounts while
discarding decisions at or before recovery; account clocks, attempts and losses
are never reset. Gaps over two seconds between valid quotes use the same policy.

An outstanding entry, position or unsettled owner at the gap permanently censors
that variant. Fresh quotes can follow its provisional exit, but no further entry
is permitted and its outcome cannot qualify for Practice. No quote means no exit.
Ten-second loss of fresh quotes still stops, as do missing/malformed timing,
source identity changes, regressions and session
changes. Gap evidence is bounded to 5,000 transitions; exceeding it stops rather
than discarding records. A replay ending inside a gap cannot pass Practice review.
The old "any stale side terminates the entire observer" behavior is superseded
only for this explicit shadow policy; broker guards remain unchanged.

October 20 equal-time repair: distinct-price quotes with the same availability
timestamp retain their recorded receipt order. The native adapter flushes before
each equal-time successor so batch boundaries cannot reorder those updates.
No timestamp is changed and the existing 1 ns insertion latency remains: a new
entry cannot fill on another quote at its submission timestamp. Native tests
cover target-first and stop-first sequences, one exit only, and split-batch
parity. Receipt order is a simulation convention, not exchange sequence proof.
Safe simulation failure metadata records stage, exception type, module/line and
pending quote count, without arbitrary exception text. Old failed runs stay
immutable; this repair does not authorize restarting a traded/expired account.

Continuous launches now record a `live_observe_from` timestamp in the frozen
experiment plan. Earlier receipts may warm the shared market workspace but are
excluded from the new native quote stream, without rewriting timestamps or
discarding stored evidence. Fresh quotes retain strict side-age checks. The
default native entry-window anchor remains the first reviewed quote; explicit
empty continuations still inherit their old deadline. October 14's user-approved
new window is a separate experiment, not a continuation or automatic reset.

The same Nautilus strategy, fees, bracket geometry and virtual-account risk checks
serve offline and ongoing simulation. Each variant owns one persistent engine.
The reader thread alone advances it; model workers deliver immutable typed
decisions through a bounded queue and never access the engine or broker.

All variants start their window from the same first reviewed market quote,
including rejected initial reviews. A delivered candidate can use only quotes
at or after its decision time, with subsequent-quote fills and existing expiry.
An opinion arriving after the SIM clock has already passed is retained as a late
delivery rejection rather than inserted into past data. Rotation never resets
positions, ownership, attempts, loss counts or P&L. The standard two-hour entry
window, three attempts, two-loss stop and all monetary/sizing limits remain.
Collection and analysis may continue after the simulation becomes entry-limited.

Native open positions continue through future quote batches until target, stop,
hold/risk exit or a genuine source fault. Quote gaps retain the existing censoring
rule. No quotes means no invented exit; a stale source, final capture or observer
stop freezes an explicitly incomplete outcome. Source switching/restarts require
a separate reviewed experiment, never automatic position reconstruction.

Live snapshots in `live-simulation.json` are provisional and explicitly cannot
activate Practice. Immutable `live-final-*.json` retains stopped outcomes. Existing
finalized capture/replay validation, fresh account preview and exact local arming
remain required. Live late-delivery suppressions can differ from later idealized
receipt-time replay and must be reviewed, not pooled as identical execution.

## Verification and remaining evidence

Actual native tests cover split-batch/offline fill parity, later decision arrival,
same-timestamp quotes across batches, account-counter retention, ten-minute hold
exit and the full receipt-observer/decision-delivery/native-exit path. Synthetic
rotation tests cover message boundaries, mutation, interruption, disk limits,
clean Ctrl+C, order-free subscriptions and legacy compatibility. Research tests
cover rotated audit, revalidation, dataset/candle export and honest session counts.
Dashboard tests distinguish live/retained/open/closed/archive states.

Live source validation and a real nonempty full-composite round trip are separate
evidence requirements; automated tests cannot establish them. No previously
incomplete trade is stitched across the overnight missing-data gap. macOS has
not been run. All new recordings, model calls and simulated outcomes stay ignored
by Git; no runtime database migration is required.

Implementation files: `pilot/receipt_stream.py`, `orderflow_collect.py`,
`orderflow_service.py`, `combined_native.py`, `combined_live_sim.py`,
`combined_replay.py`, `combined_practice_setup.py`, `combined_shadow.py`,
`research_live.py`, `research_receipts.py`, `confluence_pipeline.py`,
`confluence_dataset.py`, `learned_data.py`; `dist/desk.js`; the two continuous
launchers; new receipt/continuous simulation/research tests and frontend tests.
See `SESSION-HANDOFF.md` for final test results and actual runtime status.

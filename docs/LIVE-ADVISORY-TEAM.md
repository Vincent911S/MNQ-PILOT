# Local live advisory team — October 12, 2026

## Lossless prompt compaction — October 13, 2026

The combined manager input reached 14,041 UTF-8 bytes, exceeding the application's
14,000-byte guard before inference. This was not demonstrated model context
exhaustion. Live prompt candles and features now use explicit column/row tables
when their schemas match. Every value, timestamp, readiness flag, unit and source
hash is preserved; heterogeneous schemas remain unchanged. Retained packets and
full analyst reports are not rewritten. Each exact prompt is saved with its byte
count and SHA-256, including inputs rejected before dispatch. Oversized evidence
still fails closed; no blind truncation or budget increase is introduced.

The actual failed packet now produces a 12,566-byte manager input and completed
successfully on the existing pinned local Qwen 3.5 9B model. That diagnostic used
historical evidence and is not a new forward decision. Context remains 16,384
tokens, live output 768 tokens, with unchanged serial dispatch and daily limits.
No model replacement, strategy/risk change or broker activation was performed.

## Continuous v2 display (current)

The user approved continuous observation and 60-second classified buy/sell
pressure on October 12. Service state now includes a fresh `market_watch`
projection at each reader poll (~2 seconds). The dashboard polls ~3 seconds and
shows MONITORING between cycles, not a completed service. New data wins; slow
cycles coalesce updates and never overlap. Stop/failure/stale-source conditions
still stop inference. The collector retains its bounded 30-minute default.

Pressure method `mnq-classified-pressure-display-v1` reuses the shared ready
`delta_ratio_60s`: buy=(1+ratio)*50, sell=100-buy, rounded to tenths. Shared readiness
requires a 60-second observation span, nonzero volume and no unknown-side volume.
The display requires fresh matching market-only evidence, finite values and valid
units; no missing value becomes zero. These are observed volume shares, not rise/
fall probabilities. Price state is labeled observed 60-second movement, not a
validated market-regime classification. Qwen stance remains a separate opinion.

Daily reservations use dated folders in the existing live ledger and still count
old flat records. No spent budgets/evidence were reset. The manual profile is
unchanged. Newest-20 review projection replaces the lifetime 1,000-review display
stop; all evidence remains on disk. Local resource limits are a maximum, not a
promise of 24-hour availability or automatic recovery from unknown inference.

UI now has a compact overview, six actual Qwen role labels on the animated field,
large stance/wait values, two-line summaries and clickable full reports. Evidence
metadata and older paper/research panels are expandable. Decorative motion is
still distinguished from actual role activity. Missing news/depth are not inferred.

Verified real cycles at 01:50:50, 01:51:52 and 01:52:52 UTC on October 13,
with live UI percentages and price movement changing between polls. No trading
logic changes. See the latest session handoff for test counts and remaining limits.

## Scope and behavior

User-approved automatic observational commentary extends the earlier post-run-only
research scope. Astra High was confirmed. Trading, strategies, risk, Practice gates,
broker execution, saved captures and existing runtime databases remain unchanged.
No model weights are updated. This is an original TradingAgents-inspired workflow,
not the upstream trading graph or a validated learned execution policy.

Six Qwen roles use one immutable observation: market structure, order flow,
evidence quality, bull case, bear challenge, manager synthesis. The first three
do not see each other's answers. Debate roles see actual prior reports, allowing
challenge and reconciliation. The manager discusses direction, entry conditions,
confirmation/invalidation and reasons to wait. These are unvalidated opinions.
All roles use the same Qwen model, not six independently trained experts.
Prompts include up to 12 completed candles plus shared features; debate receives
bounded UTF-8 excerpts, with the full original reports retained for inspection.
Unavailable news, gamma, depth or fresh Kronos forecasts remain unavailable.
Kronos/Nautilus post-run work stays separate and is not fabricated as live work.

## Scheduling and integrity

- Opt-in separate process; the trading/collector path never waits for inference.
- Reads only unfinished `orderflow-*` captures; no broker login or account tools.
- Shared receipt reader/feature implementation, complete bounded byte prefix,
  fresh trade/source clock, completed candle required. This is not a claim that
  one candle establishes adequate strategy readiness or full-session coverage.
- Snapshot contains prefix hash/byte boundary, contract/connection identity,
  feature status/units/basis and coverage. Unavailable values are null, not zero.
  The immutable snapshot is hash-checked before each role. Active source prefixes
  are not final archive audits; final capture integrity remains a separate check.
- Latest evidence wins; no backlog of queued stale snapshots. One cycle at a time,
  at most once every 60 seconds when a new completed candle is available. Persist dispatch time/key before worker starts.
- Each cycle expires after 180 seconds. Source changes, stale input or stop requests
  cancel remaining roles, preserve responses and allow a later fresh observation.
  They do not retry the same snapshot. Unknown inference completion retains the
  shared lock and requires review; other inference/validation failures halt
  automatic dispatch pending inspection.
- Continuous v2 local budget: 8,640 calls (1,440 six-role cycles) per UTC day,
  130,000,000 conservative input-byte/output-token reservations, 768 output tokens
  per call, 60 seconds per call, 180 seconds per cycle. Manual 12-call/180,000
  budget is unchanged in its original ledger. No clearing spent reservations.
- A durable owner lock prevents duplicate automatic services. After a crash,
  inspect the recorded owner and any uncertain inference before resolving locks;
  never delete them merely to restart. Normal stop releases its own owner lock.
- Dashboard polls approximately every three seconds and shows actual role state,
  evidence time, expiry, reports, debate and manager output. Expired/disconnected
  conclusions are withdrawn, while reports remain inspectable. Archives detach.

## Operation

From `MNQ-Pilot/`:

1. `Open-Research-Desk.cmd` opens the isolated read-only viewer at
   `http://127.0.0.1:18772/`. All POST requests are rejected; its database is separate.
2. `Start-Automatic-Research.cmd` explicitly enables local inference and waits for
   fresh market-only receipts. `Stop-Automatic-Research.cmd` requests a graceful
   stop; a current call may take up to its bounded timeout to finish. Ctrl+C also
   stops a foreground service. Stop files target a specific owner, not future runs.
3. Start the existing `Collect-Orderflow-Research.cmd`, entering credentials locally
   and avoiding competing Topstep sessions. No orders are enabled. The collector
   still stops after 30 minutes or its event bound; starting the advisory service
   alone does not create a provider connection or start a recording.

The macOS start script requires the existing separately installed/pinned local
model and macOS environment. macOS operation is not tested.

## Continuous-feed follow-up

ProjectX documents a SignalR market stream, separate from authenticated REST limits
(historical bars: 50 requests/30 seconds; other endpoints: 200/minute):
[streaming](https://gateway.docs.projectx.com/docs/realtime/),
[rate limits](https://gateway.docs.projectx.com/docs/getting-started/rate-limits/).
This does not establish unlimited streaming capacity or uninterrupted availability.

The current capture duration/event limit is local. Removing it alone is unsafe for
availability: chart readers have a 512 MiB file bound, and storage/retention,
session/token rollover, disconnect identity and recovery need handling. A single
shared session feed with bounded rotating recordings is the intended follow-up.
This change does not silently extend captures or enable automatic reconnect.

## Verification and limitations

Windows full suite: **1,126 passed, 0 failed, 0 errored, 2 skipped** (optional
native Nautilus tests; 1,128 total). Frontend: **79 passed, 0 failed**.
New live-advisory suite: **15 passed**. macOS untested.

Offline tests cover source age/scope, missing data, immutable evidence, serial
dispatch, stale cancellation, coalescing, persistent cooldown, preserved manual
budgets, role isolation/debate, report binding, expiry and dashboard archive
separation. Real fresh-feed Qwen review and sustained performance remain pending
until a new authenticated market-only capture runs. Existing saved reviews remain
post-run evidence; they are not relabeled live. No profitability, calibrated entry
timing or improved strategy claim.

Changed implementation files: `pilot/research_team.py`, `pilot/research_live.py`,
`pilot/research_viewer.py`, `dist/desk.js`, `dist/index.html`, `dist/style.css`,
`tests/test_research_live.py`, `tests/test_visual_frontend.js`,
`Start-Automatic-Research.cmd`, `Start-Automatic-Research.command`,
`Stop-Automatic-Research.cmd`, `Open-Research-Desk.cmd`.
Documentation: this report, root `AGENTS.md`, `SESSION-HANDOFF.md`,
`CURRENT_ARCHITECTURE.md`, `MIGRATION_ROADMAP.md`.

Local operation: dedicated pinned Ollama adapter initialization succeeded; the
background service waited without making a model call against stale archives.
Graceful stop removed its own owner lock; restart succeeded. The actual browser
showed `Automatic reviews waiting_for_fresh_data`. A new market-only capture has
been requested for full live inference verification; no fresh capture was active
at publication. Tests do not establish the quality of Qwen's entry commentary.

### Freshness clock correction — October 12, 2026, 15:28 HST

Before real-feed validation, fixed scheduling to sample the live clock after the
repository produces its snapshot. A pre-read clock could make that snapshot
appear to be in the future and prevent dispatch. Explicit injected clocks retain
their deterministic semantics. Regression added; full Windows suite now **1,127
passed / 0 failed / 0 errored / 2 optional skips** (1,129 total), advisory **16
passed**. Frontend unchanged from 79 passing tests. Service restarted and waiting;
no fresh collector was active yet. Trading and collector behavior unchanged.

### First actual live review — October 12, 2026 HST

User-started capture `orderflow-20261013T012808Z-29dbbed4` supplied fresh MNQZ26
receipts. First attempt at 01:29 UTC failed before model dispatch because the
module launcher created `__main__.LiveLimits`, distinct from the canonical type
checked by `run_cycle`. CLI now constructs the canonical service; an actual
module-loading regression covers it. Failed snapshot and diagnosis retained,
original cooldown honored, no inference reservations cleared.

Cycle `team-20261013T013403Z-469beef2`: frozen as-of 01:34:03.701160 UTC, six
completed candles, six actual local Qwen calls, completed 01:34:34.739264 UTC.
Browser verified RUNNING/pending transitions and all six completed reports plus
manager `no_proposal`. Role cards moved directly below neural field; technical
metadata collapsed. Collector/advisory worker stayed active during viewer refresh.

The input itself flags depth `FUTURE_EVENT_TIME`; depth-derived features stay
unavailable. The manager counsels waiting. Output quality is not accepted as a
trading signal: the bull case refers to historical observed VWAP 30,721.14 without
clearly dating it, while the latest completed candle's observed VWAP was about
30,696.77. Preserve this ambiguity for prompt/evidence-quality follow-up; no
automatic policy change. One completed cycle does not verify sustained cadence,
full-session coverage, reconnect recovery or independently useful expert debate.

Windows suite **1,128 passed / 0 failed / 0 errored / 2 optional skips** (1,130 total);
advisory **17 passed**; frontend **79 passed**, plus 9 static checks after relocation.
Exact files in this corrective checkpoint: `pilot/research_live.py`,
`tests/test_research_live.py`, `dist/index.html`, this report and SESSION-HANDOFF.md.

Second automatic cycle `team-20261013T013903Z-a51833b6` started at 01:39:03.993498
UTC, five minutes after the first, and completed at 01:39:31.742818 UTC. Eleven
completed candles; six more actual Qwen calls; manager `no_proposal`. Browser
verified refreshed RUNNING states and completed feedback. Twelve automatic
reservations retained across the two completed cycles. First-cycle expiry also
visibly withdrew its proposal and changed the dashboard to STALE.

The second manager mislabeled partial-capture observed VWAP as "session VWAP";
its retained report is a quality defect for follow-up, not an accepted observation
of full-session VWAP. Input limitations do not establish that all directional
analysis is impossible. No prompt/model retuning or depth-policy change was made
to hide these findings. Repeated dispatch/display and expiry are verified;
sustained operation, reconnect and actionable opinion quality remain unverified.
# Depth availability and earlier-session context - October 12, 2026

Research depth now uses recorded processing availability after the collector's
bounded clock wait (at most one second of provider lead), preserving original
event/receipt timestamps. The strict adapter's default remains unchanged. A
validated complete local transport message is the research publication boundary:
intermediate crossed ladders are not published; a crossed completed book still
latches invalid. This is not an exchange snapshot or atomicity guarantee.

When a file poll ends inside a message, the projection retains one copy of the
last complete depth state, re-evaluated against the current clock. It reports
the committed receipt watermark and pending-update flag. Side freshness still
expires; malformed transport and current invalid/stale states override the copy.
No unavailable values are synthesized. Empirical policy version is now
`3-complete-transport-availability`; workspace version is
`orderflow-workspace-v3-processing-availability`. Prior artifacts remain intact.

The research collector alone may call `History/retrieveBars` once before stream
startup. It requests completed minute candles from the verified futures-session
start through the current completed-minute boundary, bounded to one day/1,440
rows. The CSV and immutable context sidecar retain source/calendar hashes,
availability, contract, missing-minute count and summary. Failure is retained
and does not prevent market-only collection. Account/order routes remain denied.

Each live Qwen packet validates the same-contract/session sidecar and CSV hash.
The earlier-session OHLCV summary and recent recorded tape are separate channels;
history does not seed depth, classified flow, exact session VWAP or trading
features. It is a startup reference, not a continuously refreshed full-session
series; the latest twelve completed capture candles provide recent context.
History/live gaps are not filled or represented as continuous coverage.

Prompts distinguish ready empirical depth from provider-verified completeness,
and permit supported price/flow opinions even when other channels are missing.
Qwen can still make semantic errors; reports remain unvalidated commentary.
No inference output reaches trading, risk or broker execution.

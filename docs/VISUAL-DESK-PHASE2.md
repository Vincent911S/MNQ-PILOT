# Visual Trading Desk Phase 2 - master dashboard

Authorized October 2, 2026 HST. Baseline: clean `f3ac839` on
`codex/visual-desk-phase1`. Implementation branch: `codex/visual-desk-phase2`.
Architecture, replay integrity and quantitative review: Astra Medium. Scoped
frontend/backend implementation: Sol. Status: complete within the approved observational/research scope.

## Approved product scope

Add a master operations dashboard with a clickable node/web representation of
specialists around a central supervisor. This is an agent topology, not a trained
neural network. Inspect current/recorded work, shared input features and readiness,
decision reasons, provenance, charts, runtime health and applicable paper/research
metrics. Preserve existing workspace, journal, risk, backtest and research tabs.

Animation represents actual recorded activity, never fictitious continuous AI
thinking. The supervisor remains a deterministic coordinator/status surface in
this phase. AI supervision and the News and Market Context Agent are Phase 3:
show planned/unavailable, not an operating feed. Depth remains provider-unverified
and disconnected from the master runtime; no invented depth/flow values.

Chart selection, timeline selection and replay position share one evidence frame.
Archived or older observations must not borrow current candles, positions, risk
metrics or feature values. Explicitly distinguish live paper state from historical
shadow evidence and synthetic demo data. Playback changes the display only; it
does not send prints to the trading engine or activate execution.

## Evidence API and storage

A read-only workspace endpoint serves bounded, verified activity records and
paired outcome/decision frames. Journal reading and analytical work occur outside
App.lock; only a short state/row copy uses the existing owner locks. File access
is restricted to the separate visual-desk directory, with safe basenames,
containment/symlink checks, size and response bounds and bounded caching.

New observation outcomes include a bounded copy of the recorded completed candles
for chart inspection. Old Phase 1 files remain readable, but missing candle
context is explicitly unavailable; do not reconstruct candles from future data.
No old journal/database is migrated, rewritten or truncated. Active files may
have an incomplete tail while being appended: expose only the verified complete
prefix. Archived truncation or interior hash corruption is an error, not evidence
to silently skip. The hash chain is an integrity check, not cryptographic proof
against a malicious whole-file rewrite.

## User-approved quantitative methods

The user explicitly approved these research-only initial methods in this session
and expects to revise/add methods later. Each output carries its method version
and scope. All calculations are observational and cannot arm entries, alter
signals/risk/sizing, promote a model or call a broker.

### MNQ directional balance v1

Read existing recorded shared values; do not implement alternate technical
indicators. Three equally weighted comparisons are:

1. Recorded trade price versus ready session VWAP.
2. Ready EMA5 versus ready EMA9.
3. Last completed candle close versus its open.

Greater is bullish, less is bearish, equality is neutral. All three inputs must
be finite, present and ready; the candle must be completed at the anchor event.
Reject future/unavailable, expired and invalidated evidence. Show the percentage
in each of bullish/bearish/neutral separately, using a deterministic rounding
allocation to sum to 100%. Missing evidence does not become neutral or a renormalized
vote among remaining indicators. Display coverage, component evidence and as-of.

This is correlated technical agreement, not independent votes, calibrated
forecast probability, market-wide news sentiment or probability of profit. It has
no predictive time horizon. Live views retain the frame's original expiry;
historical views are explicitly evaluated at the recorded time. Because capture
is once per completed bar, a live frame may expire between bar closures even
when the tick feed remains healthy. News/order flow are not included in v1.

### Strategy Monte Carlo v1

Use eligible closed trades from one read-only journal snapshot, grouped by
strategy, configured session, model version, contract (unknown remains unknown)
and original evaluation mode. Separate sources; never pool independent trials
with account-constrained ledgers or assume unknown legacy contract identity.
Exclude data-gap, malformed/nonfinite/invalid-quantity, duplicate and future-closed
rows. State sample sizes, exclusions, scope and observed dates.

Require at least 30 eligible trades over 20 **observed traded sessions**, assigned
by the shared futures trading-day function using close time. Resample fixed blocks
of two adjacent observed traded sessions, retaining the chronological trades
within each session. Select each valid block start uniformly with replacement;
join blocks and truncate to the original observed session count. Fixed seed
20261002, 1,000 paths. These are moving blocks without circular end-to-start joins.
Unknown/no-trade sessions cannot be inferred from a closed-trade journal.

Report 5th/50th/95th percentile terminal net P&L and maximum realized-trade
drawdown. Drawdown includes within-session trade steps; displayed paths/bands
sample session closes and may hide intraday drawdown. Display 20 paths plus
pointwise bands computed from all 1,000; pointwise quantile lines are not single
realizable paths or simultaneous confidence intervals. Starting cumulative P&L
is zero, not account equity. Preserve recorded costs and reuse the existing
extra-two-ticks-each-side cost-stress calculation. Report mean net expectancy,
profit factor, win rate, average R where recorded risk is available and its sample.

This simulation does not rerun fills, sizing, daily locks, margin, capital or
account-limit breaches. It does not model missing sessions, regime changes or
dependence longer than the selected block. Minimum samples are display gates,
not proof of statistical sufficiency. Repeated simulations add no independent
evidence. Walk-forward/holdout/parameter sensitivity/multiple-testing/alpha
significance are not inferred from this panel; existing M6 tools remain separate.
Bound analysis to 5,000 trades/500 observed sessions; exceeding a bound produces
unavailable, not a silently truncated favorable sample.

Method references: [arch time-series bootstrap documentation](https://bashtage.github.io/arch/doc/bootstrap/timeseries-bootstraps.html)
distinguishes fixed moving/circular and variable stationary blocks;
[Hyndman and Athanasopoulos](https://otexts.com/fpp3/bootstrap.html) explain why
serial dependence motivates contiguous blocks. Our two-session block and sample
gates are explicit initial policy choices, not statistically optimized estimates.
No new package/dependency is required.

## Verification and delivery

Cover no-lookahead, fresh/stale/missing/neutral input, archive/live isolation,
corruption/truncation/path rejection, deterministic seeded simulations, exclusions,
separated modes/contracts, original trading parity and UI interaction/rendering.
Run the full credential-free suite and exact-commit Windows/macOS CI. Inspect the
dashboard in an isolated synthetic runtime; do not start an authenticated feed,
load user credentials, mutate an existing runtime database or enable orders.
Record final results, changed files and limitations here and in SESSION-HANDOFF.
Publish the feature branch without merging, then stop before Phase 3.


## Implementation inventory

- `.github/workflows/offline-tests.yml`: adds dependency-free Node dashboard boot/syntax checks.
- `AGENTS.md`: records Phase 2 and initial research-method authorization.
- `MNQ-Pilot/dist/index.html`: default master tab, graph/inspector, frame controls,
  charts, sentiment and research panels; original tabs retained.
- `MNQ-Pilot/dist/style.css`: responsive desktop topology, phone node list,
  status styles, explicit hidden/unavailable behavior.
- `MNQ-Pilot/dist/desk.js`: read-only polling, frame selection/playback, safe DOM
  rendering, charts and evidence/ledger scope separation.
- `MNQ-Pilot/dist/app.js`: additive state event and master-tab activation only.
- `MNQ-Pilot/pilot/visual_workspace.py`: bounded verified journal projections.
- `MNQ-Pilot/pilot/visual_runtime.py`: new outcome chart context, last 100 completed
  bars from the same immutable frame; no feature/strategy calculation changes.
- `MNQ-Pilot/pilot/server.py`: read-only evidence/research routes and desk asset.
- `MNQ-Pilot/pilot/desk_quant.py`: approved versioned observational calculations.
- `MNQ-Pilot/tests/test_visual_workspace.py`, `test_desk_quant.py`,
  `test_visual_frontend.py`, `test_visual_frontend.js`: integrity, identity/time, research,
  UI boundaries and executable empty-state startup.
- `docs/CURRENT_ARCHITECTURE.md`, `MIGRATION_ROADMAP.md`,
  `VISUAL-TRADING-DESK-PLAN.md`, `SESSION-HANDOFF.md`, and this report: continuity.

## Operational limitations

Only the latest 60 complete frames / 200 records and 100 runs are served; the
original journals remain intact. Read-only ledger analysis is bounded at 5,000
rows and 500 traded sessions per group. Bounds produce explicit unavailability
rather than silently treating a partial ledger as complete. Large journal files
above 64 MiB are rejected. No journal-retention/rotation policy is introduced.
A future persistence phase should address longer retention and pagination before
claiming full-session archive browsing. The current ledger is analyzed as of the
report time, separately from whichever historical frame is selected; later trade
outcomes are never presented as evidence available at that frame.

Existing legacy adaptive research and paper routing remain as before; the new
observational desk cannot activate, replace or promote them. The separate Practice
order/fill/protection certification is still pending. Phase 3 AI supervision and
news/context scanning are not implemented or running. Phases 4-6 remain proposals.


## Acceptance evidence (October 2, 2026 HST)

- Final credential-free Windows Python 3.12.10 suite: **678 passed / 0 failed /
  0 errored / 0 skipped**. Network audit blocks broker/external calls.
- Dependency-free Node VM startup test: **1 passed / 0 failed / 0 skipped**;
  JavaScript syntax checks and `git diff --check` passed.
- Isolated synthetic browser QA: clean empty startup, selected archive,
  clickable specialist inspector, frame stepping/playback, candle/decision
  alignment, research curves and percentile summaries, old workspace navigation,
  desktop and 390-pixel phone layout. No authenticated market session was used.
- Review corrected null-to-zero rendering, a no-frame startup dereference,
  hidden-state CSS overlays, topology overlap and misleading historical labels.
  A concurrently edited security fixture initially failed; frozen final source
  passes with the exact rejection assertion retained (no acceptance weakening).
- Existing deterministic replay/parity tests remain in the full suite. Trading,
  strategy, risk, entry/exit, sizing, orders and existing adaptive behavior unchanged.
- Local synthetic QA artifacts live under ignored `reports/phase2-qa/`. Existing
  runtime databases, backups and credentials were not loaded or modified. No
  runtime data is staged/published.

Implementation commit: `ba4527a4928b819dee8ca33e0505002e4c3af970` on
`codex/visual-desk-phase2`, pushed to private `origin` with matching remote SHA
and upstream configured. [Exact-commit CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/37089595756) passed all four
Windows/macOS Python 3.11/3.12 jobs: **678 Python tests + 1 JavaScript test each**,
zero failures/errors/skips. Both Python summaries and JavaScript pass counts were
read from the job logs. macOS offline behavior is CI-tested; authenticated macOS
provider/UI behavior is not claimed.

This docs-only acceptance checkpoint follows the verified implementation commit.
The final local/remote SHA and clean working tree are checked after its push.
No merge, force push, runtime data publication or next-phase implementation occurred.
Stop here; Phase 3 remains unstarted.

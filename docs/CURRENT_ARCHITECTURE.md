# MNQ PILOT: current architecture and migration assessment

## Core momentum implementation - October 25, 2026

User approved a simpler momentum baseline for Core validation. See
[CORE-MOMENTUM.md](CORE-MOMENTUM.md) for frozen rules, commands and limitations.
One deterministic rule now runs through the shared native account without
Kronos/Qwen dependencies. Existing risk limits and broker behavior are unchanged.
Offline preserved-data replay completed one uncensored round trip; it is not
forward acceptance or proof of edge. Fresh forward lifecycle, Core operations
integration and separate locally armed Practice certification remain pending.
The current standalone capture is allowed to finish; no restart or orders.


October 20 shadow timing repair: `combined_quotes` supplies the same price-free
stale-side markers to streaming native simulation and finalized replay. Flat
accounts can resume on fresh quotes without replaying gap-era decisions. Any
outstanding entry/position/unsettled owner at a gap remains censored and cannot
qualify for Practice. No stale prices reach Nautilus; risk clocks/counters and
broker protections are unchanged. See `CONTINUOUS-RESEARCH.md`. Offline lifecycle
tests pass; real full-composite acceptance still requires fresh forward evidence.

October 13 startup bridge update: v2 uses four bounded same-interval publication
attempts with immutable per-attempt artifacts, hash validation and actual arrival
provenance. v1 remains readable. Only missing valid history is retryable; malformed
data and transport failures stop. See `CONTINUOUS-RESEARCH.md`. Existing collector
processes are not hot-patched; risk, strategy and broker behavior are unchanged.

## Continuous market-only research - October 13, 2026

The opt-in collector rotates physical receipt chunks while preserving one logical
source, connection, sequence and prefix digest. A frozen manifest reader feeds
the same workspace, audit/export and native replay paths. Ongoing Nautilus uses
the existing strategy with persistent per-variant engines owned by the receipt
reader thread; a bounded model-worker queue delivers frozen decisions. The UI
reports actual native positions and marked/settled simulated P&L. Rotation does
not reset account limits. Source faults stop rather than fabricate continuity.
No broker behavior or Practice arming changed. See `CONTINUOUS-RESEARCH.md`.

## Combined learned shadow and isolated Practice buildout - October 12, 2026

The opt-in combined observer now freezes 128 completed same-session candles,
runs four local Kronos paths, gives the matching evidence to the six-role Qwen
team and records three deterministic policy variants. Native Nautilus quote
replay consumes those frozen forward decisions after capture finalization. It
does not re-infer historical opinions or masquerade as a directional analyst.
Public research discovery supplies an unreviewed hypothesis queue, never code,
automatic risk changes or candidate promotion. See [protocol](COMBINED-SHADOW.md).

One completed historical request repairs the collector's partial startup minute
in a separate immutable sidecar. Its actual availability gates later use; original
history and live receipts remain intact. Shared Market ATR may use this qualified
context only within the new combined experiment, not existing strategies.

The new disarmed `CombinedPracticeRun` routes typed proposals through the existing
deterministic account/risk/order manager. A single shared market feed serves
recording and management; research runs on a separate bounded serial worker.
Current source faults, stale/changed evidence and mismatched account/contract
permissions block entries. Old manifests cannot arm the new experiment. Existing
candidate dispatch gains default no-op/preserved entry-planning extension points;
legacy signals, risk limits and order behavior remain unchanged.

Implementation and offline/native component tests are complete. The first real
combined capture and native replay are verified, but the full composite produced
no candidates. Nonempty, uncensored shadow replay, fresh read-only account preview
and exact local arming are still required before Practice orders. Offline evaluator
code has its own pinned revision; forward model/feature/decision/risk code remains
bound to the original experiment. Equal-time quotes, including distinct prices,
preserve receipt order across native batches without synthetic timestamp offsets.
New orders retain insertion latency; actual time regressions still reject.
No funded/live activation, trained profitable policy or unattended certification.

## Research depth and session context - October 12, 2026

The order-flow workspace publishes empirical depth at complete local-message
boundaries, honoring bounded recorded processing availability. A fresh committed
copy bridges an in-flight message, with its own watermark and unchanged expiry
and fault checks. Strict adapter callers retain their default behavior.
`research_session_context` adds a bounded, hash-verified earlier-session OHLCV
sidecar to market-only capture and Qwen evidence; it does not alter feature or
trading warm-start. See `LIVE-ADVISORY-TEAM.md` for provenance and limitations.

## Continuous advisory presentation - October 12, 2026

The isolated research viewer now presents a compact market-watch overview and
six actual Qwen role nodes. `research_live.market_watch` projects existing shared
ready features into classified 60s buy/sell volume shares, observed price movement
and ATR/depth availability; it is not a new trading signal or forecast. Service
polling stays separate from one serial inference worker. Continuous v2 dispatches
new-candle snapshots no faster than every 60s; all prior source/freshness/expiry
and uncertainty guards remain. Local daily budgets and evidence retention are
specified in `LIVE-ADVISORY-TEAM.md`; manual research/production remain unchanged.

## Live advisory extension - October 12, 2026 HST

An opt-in `research_live.AdvisoryService` reads existing market-only receipt
prefixes through the shared `WorkspaceRepository`. Its single reader continuously
refreshes evidence while a separate worker runs six bounded serial Qwen roles.
The initial analysts are independent of earlier reports; bull, bear and manager
receive the actual earlier outputs. Immutable snapshots retain source prefix,
contract/connection, feature quality, code/model pins and causal review time.
The shared research-team dispatch lock serializes manual and automatic inference.
Live reports expire, detach from archives and never reach strategy/risk/execution.
The normal app does not start inference. A separate local viewer and explicit
start/stop launchers provide operation. [Details](LIVE-ADVISORY-TEAM.md).


## Cohesive local analyst team - October 11, 2026 HST

`research_team_evidence` joins matching, hash-verified candle/Kronos/Nautilus
artifacts, recomputes forecast errors and separates fixed-policy simulation from
forecast evaluation. `research_team` records six serial analyst/debate/manager
calls and validates bounded JSON. Its optional local Ollama/Qwen adapter is
isolated from the existing M7 provider and all broker tools. One verified prior
proposal may inform the manager, labeled unvalidated; no weight updates occur.
`GET /api/research-team` is a read-only projection in the Master Desk. Opening the
UI never invokes inference; archived chart frames do not inherit current reports.
The workbench launches explicit offline jobs. This adapts TradingAgents roles in
original MNQ code; the upstream trading graph is not installed or executing.
[Boundaries, setup and verification](TRADINGAGENTS-SUPERVISOR.md).

## Isolated learned research foundation - October 11, 2026 HST

`learned_data` exports explicitly selected, audited capture candles through the
shared Market builder or imports declared-contract CSV with modeled availability.
`kronos_research` provides frozen local forecasts, causal windows, sampled paths,
persistence/drift comparisons and immutable digest-bound evidence. A separate
`nautilus_offline` BacktestEngine prototype verifies one simulated round trip,
subsequent-bar fills and fees. They share evidence input, not an execution policy;
Kronos forecasts do not drive orders. Optional dependencies and pinned weights live
in ignored `.venv-learned`; the normal app has no new imports or behavior changes.
The workbench launches explicit offline jobs. No training, promotion, account
activation or full strategy acceptance is claimed. TradingAgents remains a proposed
slow research supervisor. [Implementation and evidence](LEARNED-STRATEGY-RESEARCH.md),
[framework assessment](TRADINGAGENTS-ASSESSMENT.md).

## Bounded multi-session corpus - October 9, 2026 HST

The existing source-at-a-time streaming audit/dataset builder separates raw-corpus
capacity (8 GiB combined, 512 MiB/source, 100 sources) from compact derived evidence
(512 MiB encoded, 500,000 accepted/rejected observations). Each extraction receives
the remaining byte/row budget. Plans retain explicit limits; dataset metadata,
feature schema, observation policy and holdout identity stay unchanged. There is
no persistent cache or alternative feature path. Source revalidation and evidence
preservation remain mandatory. [Scaling report](RESEARCH-CORPUS-SCALING.md).

## Independent depth integrity and local workbench - October 8, 2026 HST

`DepthTransport` validates depth receipt continuity and local message groups
independently of the empirical book observer. Incomplete live groups withhold
liquidity; incomplete finalized groups invalidate archive/dataset use. Book
faults survive session rollover; recovery requires a fresh connection and warmup.
`orderflow-workspace-v2-depth-integrity` binds this eligibility change into research
and shadow compatibility. Local message grouping does not imply exchange atomicity.
The workspace displays first-fault evidence and recovery instructions.
`research_workbench` guides explicit offline archive/campaign selection, actual
CSV reference import and frozen shadow selection through existing implementations.
It has no broker authority. [Evidence and operating guide](DEPTH-RECOVERY-WORKBENCH.md).

## Shared causal sampler and live reader repairs - October 8, 2026 HST

`confluence_observation.ReceiptSampler` now defines versioned first-trade receipt
sampling and gap availability for both dataset and shadow. Repository callbacks
preserve that causal prefix independently of UI polling. Shadow checks actual
delivery time after replay; legacy artifacts do not silently enter v2 scoring.
The archive/live reader freezes its byte boundary before its default clock and
reports incomplete-prefix reasons. `chart_reference_import` provides actual
user-exported VWAP references with import-time availability and immutable archives.
`buildout_readiness` is an observational checklist, never an authorization source.
New collector launches retain local transport grouping without assuming exchange
atomicity. [Live verification and depth limitation](ORDERFLOW-PARITY-LIVE-CHECK.md).

## Capture-to-research integration - October 8, 2026 HST

`confluence_pipeline` audits finalized captures, preserves immutable campaign
plans/results and invokes the shared dataset/research implementations. The desk
projects verified campaign progress and frozen-shadow evidence through the
existing read-only workspace endpoint, including when market evidence is absent.
`confluence_status` verifies saved model/observation bindings; completed shadow
runs remain historical. Frozen shadow inference requires matching feature version,
contract and a session later than evaluation. There is no execution connection.
See [pipeline contract](CONFLUENCE-PIPELINE.md). The historical training/observer
sampling mismatch was resolved by the shared versioned sampler described above;
old artifacts retain their original semantics and require explicit compatibility.

## Observational flow workspace - October 8, 2026 HST

The approved branch adds one read-only market projection shared by archived
receipt replay, chart APIs and research observation construction. Original trade
provenance and bounded availability checks feed existing Market arithmetic;
empirical depth remains provider-unverified. The chart includes local drawings,
display-only indicators, footprint/profile and cumulative Practice evidence.
Neural challengers are offline research artifacts and gated shadow observations,
with no execution adapter or production strategy replacement. The first real
dataset has insufficient sessions; no model is promoted. External TradingView
VWAP/options references are separate from calculated features and not yet connected.
[Components, verification and outstanding gates](ORDERFLOW-NEURAL-WORKSPACE.md).

Existing strategy/risk/order behavior is unchanged by this addition. Full
automated Practice trade management remains unverified; the previous interrupted
Channel10 trade has been financially reconciled and preserved.

## Practice v14 event availability - October 7, 2026 HST

The Practice owner now waits at most one second for a future-dated market event
before producing bars/signals. The original receipt/event identity and shared
calculations remain unchanged; suppressed signals are never queued. Readbacks
and protection management continue during the wait. Untimed unchanged BBO patches
cannot refresh side ages; unknown/changed values remain invalid. Normal
pre-intent plan drift skips a setup; uncertain mutations still halt.
[Verification and provider gate](PRACTICE-TIMING-REPAIR.md).

## Explicit overnight Practice profile - October 6, 2026 HST

Policy v13 adds named overnight-v1 with exactly six total attempts and 360 minutes,
restricted to the frozen three-candidate team. Standard defaults and historical
policies remain unchanged. CLI profile, separate local manifest and explicit
console confirmation must agree. Both profiles share the same cumulative account
path, strategy/owner logic and all remaining protections. No automatic activation.
[Report](PRACTICE-OVERNIGHT-PROFILE.md).

## Practice v12 initial visibility grace - October 6, 2026 HST

The owner tolerates only a narrowly validated, bounded initial missing-parent
history read while keeping all mutations disabled and the account owner locked.
Complete subsequent broker evidence is still required for management. Offline
version-5 resolution identifies interrupted management without claiming manual
intervention or automated-strategy acceptance. UI/ledger preserve that distinction.
[Report](PRACTICE-ENTRY-VISIBILITY.md).

## Expired Practice startup proof - October 6, 2026 HST

Version-4 offline resolution covers only approval-expired setup before preflight,
with a plan/blocked journal and no order/receipt activity. Fresh empty broker
recovery and prior balance continuity are required before durable proof and
reservation archival. No fabricated FINAL or automatic resume is introduced;
existing authorization, execution and account limits remain intact.
[Report](PRACTICE-EXPIRED-SETUP-RECOVERY.md).

## Practice v11 signed targets and rejected-entry proofs - October 5, 2026 HST

Short target offsets now carry a negative sign at the broker boundary; long
signs and internal strategy geometry remain unchanged. Typed sanitized rejection
metadata is retained without retry. Version-3 offline proofs can reconcile one
strictly matched rejected/unfilled dispatch and preserve its account attempt
count, while existing historical proofs remain valid. No new execution path is
activated. [Report](PRACTICE-SHORT-TARGET-FIX.md).


## Account-level Practice display - October 5, 2026 HST

The read-only desk projects cumulative recorded account history across execution
runs, with explicit manual-resolution attribution and separate automatic-strategy
rankings. Live state remains the latest runner snapshot; archived run views are
optional. No changes to execution or risk calculations.
[Details](PRACTICE-CUMULATIVE-DASHBOARD.md).


## Practice readback recovery - October 5, 2026 HST

Readback validation now carries sanitized stage/field diagnostics to the owner
thread for durable failure recording. A separate offline proof can financially
reconcile one manually intervened, flat Practice trade; original failed evidence
is preserved and manual outcomes are excluded from strategy performance. Actual
P&L and counts still carry into shared account limits. No automatic resumption.
See [recovery report](PRACTICE-READBACK-RECOVERY.md).


## Isolated Practice team and historical bootstrap - October 5, 2026 HST

V10 adds an explicitly scoped three-candidate Practice policy, separate local
manifest/launchers, shared TeamMarket feature store and deterministic batch
selection. Account ownership is acquired before dispatch and released only by
the existing reconciliation path. EMA long/short and Channel short use their
frozen geometry through direction-aware native bracket validation, marking and
fill reconciliation. Production strategy/risk dispatch is unchanged.

A bounded startup-only history reader seeds completed OHLCV into the shared
CandleMarket. A fixed seam excludes historical/live overlap; buffered receipts
are replayed only into market state, with entries suppressed. Fresh live ticks
still pass the unchanged age/gap checks. History and receipts retain separate
provenance. The read-only desk exposes per-candidate readiness, suppression and
account ownership. [Details](PRACTICE-TEAM-WARM-START.md).

## Non-price quote patches — October 5, 2026 HST

V9's shared isolated Practice feed ignores matching GatewayQuote patches with
neither bestBid nor bestAsk without refreshing any price/event/receipt time.
Identity is still checked, and real bid/ask updates and trades still require
their own timestamp. lastUpdated is not substituted. This handles a captured
price-less patch that previously halted the runner. [Report](PRACTICE-METADATA-QUOTE-FIX.md).


## Practice startup approval revalidation — October 5, 2026 HST

V8 revalidates the complete local approval, exact source hashes, expiry and
existing session gate after each interactive/preflight wait and before feed
startup. Closed-session initial launches fail before credentials/reservation.
Already-started lifecycle/protection behavior is unchanged; expiry does not
disable protective exits. This fixes an observed long-open launcher carrying
expired startup approval forward. [Report](PRACTICE-STARTUP-REVALIDATION.md).


## Persistent Practice feed diagnostics — October 5, 2026 HST

[V7 connection investigation](PRACTICE-CONNECTION-DIAGNOSTICS.md) retains fixed
feed error/class, failure stage/time, frame and heartbeat timing and safe server
close flags in the run journal and FINAL. It does not retain provider error prose
or credentials. Existing strict feed checks and single-owner execution remain.
The desk distinguishes early flat shutdown from duration completion and exposes
completed-minute history progress. A separate 20-minute read-only launcher can
observe full warmup without granting mutations. Original connection cause and
multi-contract execution remain unverified pending provider evidence.


## Zero-order failure resolution — October 5, 2026 HST

[V6 resolution](PRACTICE-ZERO-ORDER-RECOVERY.md) validates immutable failed-run
evidence against fresh same-session read-only provider observations, writes a
separate proof, then archives the original reservation. Retained-run reads verify
that proof each time; account-path accounting includes the unchanged zero-order
outcome without resetting history or reclassifying it successful. This grants
no order permission and cannot resolve any attempted/partially filled order.

## Practice checkpoint recovery — October 5, 2026 HST

[V5 recovery](PRACTICE-CHECKPOINT-RECOVERY.md) adds exclusive staging, narrowly
bounded retries of Windows atomic-replace conflicts and sanitized local I/O
diagnostics. Journal writes and broker mutations retain their no-retry behavior.
The single state owner still enforces unchanged market freshness and risk gates.
Persistent status publication failure halts and can produce an independent
immutable failure FINAL; it never releases an unresolved account reservation.
The first actual candidate run submitted no orders and remains preserved as
`review_required`; explicit reconciliation is required before another execution.

## Bounded Practice candidate workspace — October 4, 2026 HST

V4 applies user-approved 5–10 MNQ sizing with $250 planned risk and the v3
$1,000 daily net-loss stop. Quantity incorporates fees/slippage, daily target
headroom and overall reserve; insufficient room for five contracts blocks entry.
Frozen ATR stops/2.5R targets are unchanged. Fill reconciliation handles complete
quantity across multiple trade rows, weighted averages and quantity-scaled costs.
Candidate-only readback opts into fractional-tick average prices; actual fills
and order prices remain tick aligned. Observed partial/inconsistent exposure
halts without further mutations, retaining native protection and reservation.
Provider verification of multi-contract short brackets remains pending.

Version v2 adds `practice_readback`: one read-only worker collects complete
account/history snapshots without blocking trade consumption. The main owner
alone journals and applies results or dispatches orders. A pending/unconsumed
read blocks mutations; an entry requires a reconciled snapshot <=2 seconds old
at dispatch. Errors/late results halt; cancellation stops subsequent endpoints
and shutdown joins before credential cleanup. Market freshness is unchanged.
The UI distinguishes current account freshness from final archived exposure.

[Implementation and runbook](PRACTICE-CANDIDATE-EXPERIMENT.md): separate
`practice_candidate` process owns deterministic signal/risk/order state, reusing
the frozen completed-bar research calculations. `practice_policy` pins the first
bounded short experiment, continuous virtual $50K account path and fee schedule.
`practice_candidate_client` retains one-use transport permissions and durable
intent-before-send; no retries after uncertain mutations. Native protection,
terminal order history, consecutive flat readbacks and balance reconciliation
are required. `practice_records` retains hash-chained runs/raw receipts and
descriptive versioned reviews; uncertainty holds an exclusive account reservation.
`practice_desk` on loopback 18769 serves read-only account, position, P&L, orders,
candidate ranking and archived-run views without creating an App/broker/database.
Implementation is disarmed; corrected authenticated read-only preview passed.
Exact arming approval and short-side provider certification remain pending.
No production strategy/risk/legacy order edits.

## Read-only forward dashboard — October 4, 2026 HST

[Heatmap](FORWARD-DASHBOARD.md): `/api/forward-paper` projects bounded existing
forward-run JSON into a separate master-desk panel. `forward-panel.js` owns
selection/display only; the collector remains the sole producer. A standalone
`forward_dashboard` shell uses isolated UI state and rejects every POST, allowing
viewing without touching the running collector or existing runtime databases.
Stale/censored evidence is explicit; candidate account P&L is not a portfolio.

## Standalone frozen-candidate forward paper testing — October 4, 2026 HST

[Forward testing](FORWARD-PAPER-TESTING.md) adds a separate user-operated
`forward_live` process, not an App/production strategy registration. Its client
blocks account/order routes at call and transport boundaries. A bounded queue
separates the market socket from one state-owning consumer. `forward_paper`
reuses completed-bar research calculations and the existing tick-paper Engine,
with separate accounts for the eighteen frozen candidates. Receipt-time gates,
partial-minute exclusion and censoring prevent fabricated reconnect outcomes.
`forward_replay` reuses the same consumer with recorded processing/receipt times;
source/calendar/input hashes must match. Fresh-run accounts are not a continuous
multi-day prop account model. Runtime credentials, receipts and reports stay
ignored; existing databases and trading paths are untouched. Provider operation
and complete-session evidence are still pending local launch.
Forward version v2 additionally supports explicit `ny`/`all` paper-session modes;
launchers select the user-requested start-now extended mode. The selected session
is frozen and reproduced in replay; existing production settings are unchanged.

## Offline strategy-family screening — October 3, 2026 HST

[Strategy search](STRATEGY-SEARCH.md) adds a standalone research CLI, frozen
typed variant/observation definitions and causal entry-observation caching.
`research_strategies.py` supplies six research-only signal families;
`strategy_search.py` subclasses CandleEngine and reuses existing Engine.scan,
paper risk/sizing/fills and account gates. No production strategy dispatch,
dashboard selector, M6 trade-provenance gate or broker adapter changes.
The separate candle screening path censors open exposure at gaps/end rather than
inventing outcomes. Every experiment remains exploratory and cannot promote.
Source hashes, frozen selection and private result ledgers are retained locally.

## TradingView chart adapter and local research connector — October 3, 2026

[TradingView integration](TRADINGVIEW-INTEGRATION.md) adds a passive local
Lightweight Charts renderer to the master desk. Existing recorded-frame data
selection owns provenance; the adapter owns display, viewport and interaction.
Backend additions are two explicit static asset routes only. The separately
configured Codex MCP has successful OAuth but awaits a new-session read check.
It does not connect M7, route orders or provide the embedded chart's market data.

## Animated neuron presentation — October 3, 2026 HST

[Neuron-field refinement](VISUAL-NEURON-FIELD.md) adds a passive canvas renderer
for the existing observational agents. `desk.js` supplies explicit evidence or
playback pulses; the renderer owns only bounded visual animation. Static asset
serving includes `neuron-field.js`. Trading/research ownership is unchanged.


## Visual command center presentation refresh — October 3, 2026 HST

[Visual refresh](VISUAL-COMMAND-CENTER.md) adds frontend-only readiness history,
journal sequence counts and candle volume around the existing agent topology.
All data comes from existing read-only payloads. Ownership, API, quantitative
methods and execution boundaries are unchanged. No new service is activated.


## Visual Trading Desk Phase 3 implemented - October 2, 2026 HST

[Phase 3](VISUAL-DESK-PHASE3.md) adds a standalone M7 research/news process,
explicitly operated through `tools/run_supervisor.py`; App never starts it or waits
for its work. `research_supervisor.py` owns the separate versioned SQLite store,
persistent budgets/claims, frozen registered evidence, strict research-only outputs,
uncertain-model recovery lock and human-selected M6 proposal registration.
`news_context.py` owns bounded allowlisted RSS/Atom metadata, receipt availability,
linked revisions/retractions, entity mappings and typed context assessments.

The additive read-only `/api/supervision` endpoint creates no missing store.
The master desk shows actual current service/job/source/proposal evidence separately
from archived market frames and Phase 2 technical balance. Services remain disabled;
no real feed, model, cloud service or broker was activated. Legacy adaptive, M6,
strategy, risk and order ownership are unchanged. Proposal registration is not
scientific evaluation, holdout consumption or production promotion.

Local and all four Windows/macOS Python 3.11/3.12 CI jobs passed 715 Python +
4 JavaScript tests each, zero failures/errors/skips, on `94255db`. Desktop/phone
synthetic UI checks passed. Private publication/CI evidence is in the phase report. Earlier unstarted-M7 statements below are
historical checkpoints. Phases 4-6 remain proposed, not authorized.

## Visual Trading Desk approval - October 2, 2026 HST

The user approved [Visual Trading Desk phases 1-3](VISUAL-TRADING-DESK-PLAN.md):
observational runtime/evidence integration, chart-linked operations UI, then M7
supervised AI research. [Phase 1](VISUAL-DESK-PHASE1.md) now adds a bounded
observational M3/M4 worker and separate activity journal to App, with completed-bar
immutable capture and an additive snapshot. Local offline verification is 649
passed, zero failed/errored/skipped; all four Windows/macOS Python 3.11/3.12 CI
jobs also passed 649 each on `ee816ff`. Phase 1 is complete within observational scope.
Phase 2 is complete within observational scope; see [Phase 2 report](VISUAL-DESK-PHASE2.md).
Local and all four Windows/macOS CI jobs passed 678 Python tests plus 1 JavaScript
startup test, zero failures/errors/skips, on `ba4527a`. Phase 3 is implemented as described above. Phases 4-6 remain proposed. Existing trading rules and disabled
broker-adapter status remain unchanged. Practice certification is still pending.
This current authorization supersedes historical stop-before-M7 instructions
only within the bounded plan; historical implementation statements below remain
checkpoint records. The backend observational runtime and Phase 2 master UI now exist; AI/news agents
now exist as disabled research services. M4 remains observational and is not the trading dispatcher.

### Phase 2 master desk boundaries

The default Master desk adds central-supervisor topology and specialist inspection,
frame-linked candles, durable timeline/replay controls and research metrics. Browser
requests are read-only: `/api/visual-desk` projects verified activity journals;
`/api/desk-research` analyzes the current local closed-trade ledger. `desk_quant.py`
implements the specifically approved versioned directional-balance and moving-block
Monte Carlo methods. No sentiment is supplied for stale/missing inputs. Ledger
analytics are not as-of inputs to historical frames; scopes are labeled separately.

Each new outcome carries at most 100 completed candles from its frozen frame.
Pre-existing journals lacking chart context remain readable with unavailable charts;
no migration occurs. The API verifies hashes and identity before publishing complete
outcome/decision pairs; active partial tails, bounded responses and archive errors
are explicit. The UI retains all original workspace controls, and its shadow
supervisor cannot submit broker orders or change paper trading rules.

## Practice certification - in progress, September 28, 2026 HST

The user approved Practice integration after M6. The first deliverable is a
strictly read-only provider preflight; [plan](PRACTICE-CERTIFICATION.md).
The initial real-provider read-only account check passed. An isolated single-order
diagnostic and strict normalized readback are implemented offline; real order/fill
evidence and certification remain pending. See [bounded test](PRACTICE-SINGLE-ORDER-TEST.md).
The strategy execution adapter is still disabled/unwired. No certification, order-test approval or funded/live
activation is implied. M7 has not started. This supersedes the historical next-step
approval status below, but retains all safety and methodology requirements.

## M6 offline research platform - September 28, 2026 HST

[Phase report and usage](M6-RESEARCH-PLATFORM.md): a separate offline evaluator
records immutable signal-time feature observations, then evaluates every emitted
candidate in overlapping independent trials and a constrained account simulation.
It reuses Market.signals, Engine, shared risk sizing and paper fills. The existing
UI, adaptive selector and production dispatcher are unchanged.

Dedicated append-only evidence storage retains definitions, candidates, outcomes,
failed runs and one-use holdouts. Chronological validation reuses the existing
logistic fitter with training-only normalization, validation-only thresholds,
receipt-availability cutoffs, outcome-horizon purging and embargo. A strict paired
shadow comparator cannot promote models. Trade-price excursions are labeled;
independent distributions are never shown as account equity. No runtime DB was
migrated, broker connected, or strategy/risk/order rule changed.

The new M5 broker adapter remains disabled and unwired. Real-provider readback
integration and controlled Practice certification remain required before its
activation. M7 is not started. Verification/publication evidence is in the report.

## M5 risk/execution boundaries — September 28, 2026 HST

[Phase report](M5-RISK-EXECUTION.md): original risk arithmetic now lives in
`pilot.risk`, with compatible domain entry points. Engine uses the shared entry
gate and `PaperExecutionMixin` for unchanged fill/exit mechanics. AccountSnapshot
and ShadowRiskDecision provide a fresh typed boundary over opt-in M4 decisions.
M4 is still not connected to the running trading dispatcher.

A new dedicated IntentStore and disabled-by-default PracticeExecutionAdapter
provide durable claim-before-send, account reservation and typed reconciliation.
Neither existing Practice launcher nor dashboard activates them. A separate
Practice risk approval, existing account/local enable guards and fresh state are
required. Unknown results never auto-resend; readback never removes protection.
Normalized authoritative readback collection, controlled Practice certification
and activation remain separately scoped. No runtime database was migrated.
Local verification: 541 tests pass; exact-commit CI is recorded in the phase report.

## M4 decision boundary — September 28, 2026 HST

`pilot.decision` now implements opt-in deterministic shadow arbitration over M3
records. [M4 report and integration contract](M4-DECISION-ENGINE.md) define source
pins, feature gates, priority, opposing-signal rejection, correlation groups,
stable ties and immutable attribution. Scores are not aggregated as probabilities.
The default policy preserves existing continuation candidates. Empirical depth
remains diagnostic-only. Production Engine/strategy/risk/order paths are unchanged.
Local acceptance: 504 tests pass; publication/CI evidence is in the report.
M5 risk/execution extraction is not started.

## M3 interfaces implemented — September 28, 2026 HST

[Approved M3 scope](M3-AGENT-INTERFACES.md): immutable feature observations and
continuation candidates around shared calculations. Existing production paths
remain in control. M2 empirical inputs retain their policy and limitations.
No standalone regime classifier exists in the inspected code; the interface
marks classification unavailable rather than inventing a rule in this phase.
The new `pilot.agent_contracts` and `pilot.agent_interfaces` modules are opt-in;
the dispatcher is unchanged. Callers capture under their existing serialization
and consume immutable outputs with explicit validity and per-feature readiness.
Local acceptance: 481 tests pass; see the phase report for CI evidence.

## Current M2 policy — September 25, 2026 HST

The explicitly authorized [empirical observation policy](M2-EMPIRICAL-POLICY.md)
separates usable research measurements from provider-verified capabilities.
Shared formulas and a separate event-processing wrapper preserve strict-mode
behavior. This does not connect depth metrics to strategy, risk, orders or the
dashboard. Provider confirmation remains a production-assurance follow-up;
M1 acceptance and existing production calculations remain unchanged.

`EmpiricalDepthObserver` composes the existing `ProjectXDepthAdapter` and shared
book arithmetic. Defaults are a two-second observation window, five observed
levels per side and ten-second per-side event/receipt freshness. Typed outputs
carry policy/configuration, identity, empirical assumptions and explicit
provider-unverified/trading-unauthorized labels. Offline `--empirical` replay
publishes separate strict and empirical results. Recovery requires new warmup;
stale/invalid state cannot be repaired by one later mutation. Local verification:
464 tests pass; preserved-capture strict results are unchanged. M2 empirical
engine scope is complete; verified production depth remains deferred.

## Historical checkpoints

The earlier provider-blocker statements below are superseded for bounded
empirical observations, not for verified production-depth claims.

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

September 21 final acceptance: **M1 ACCEPTED WITH DOCUMENTED LIMITATIONS**.
Fixed-code initial/reconnect handoffs and visible candles passed, including
successful retries of two real empty tails. Two-epoch nonempty replay parity
and recording integrity passed. All four CI jobs pass 397 tests. See
[final live evidence](M1-LIVE-VALIDATION-2026-09-21.md). The conditional chronology
below is historical; its M1 pending status is superseded. No further M2 work
starts in this closeout; next-increment approval is still required.

Current increment: [offline depth semantics study](M2-DEPTH-SEMANTICS.md), a
bounded diagnostic of the preserved capture. It compares hypotheses, never
publishes a ready book, and leaves the synthetic model and live paths unchanged.
Same-stream best-price agreement does not certify quantities or completeness.

Prior increment: [standalone depth evidence probe](M2-DEPTH-PROBE.md), following
the [provider depth review](PROJECTX-DEPTH-REVIEW.md). The user activated Level 2;
the [September 21 capture](M2-DEPTH-LIVE-CHECK.md) confirms MNQ API depth delivery.
Startup sentinel timestamps and quantity semantics require review. The isolated diagnostic
does not feed a book, feature, strategy or UI. No production depth adapter or
verified snapshot/reset semantics exist. Bookmap Global and BookmapData CME
remain separate subscriptions; a Bookmap bridge is not implemented.

Prior increment: [M2 synthetic depth state](M2-SYNTHETIC-BOOK.md), an offline
single-writer bootstrap/update/invalidation model built on the
[depth contracts](M2-DEPTH-CONTRACTS.md). No runtime wiring or feature calculation.
M1 is **CONDITIONALLY COMPLETE / LIVE VALIDATION PENDING** under the user's
2026-09-18 exception. Live prints, handoff, reconnect and nonempty replay still
require evidence before dependent M2 integration.

Prior M1 closeout: [acceptance record](M1-CLOSEOUT.md). This adds subscription
acknowledgement before ingress publication and a source-bound 2026 MNQ Labor Day
override. Read-only inspection confirmed the selected legacy database still
matches its preserved backup. Full M1 sign-off remains pending real-provider
evidence and the explicitly listed calendar/scope dispositions.
The dated increment reports and original audit below remain historical records.

Latest bounded M1 increment: [offline recording evidence audit](RECORDING-EVIDENCE-AUDIT.md),
which inspects an explicitly selected SQLite journal through a bounded read-only
snapshot. It reports persisted structural evidence and does not verify provider
delivery, engine application, replay parity, readiness, or session completeness.
Prior application implementation: [source-evidence-bound calendar policy](CALENDAR-POLICY.md),
with strict source/version/date binding and fail-closed validation for the shipped
calendar. The policy reviews CME regular hours, holiday-affected ranges and the
quarterly expiry rule, but adds no real holiday interval overrides.
Prior implementation: [bounded coverage-driven history](COVERAGE-HISTORY.md),
with typed plans, request/row/cache limits and closure-aware cache reuse.
Prior application implementation: [versioned replay bundles and golden parity](REPLAY-BUNDLES.md),
following [reconnect recovery and epoch evidence](RECONNECT-RECOVERY.md) and
[calendar-aware feature readiness](FEATURE-READINESS.md).
The first real runtime migration is now [verified offline](RUNTIME-MIGRATION-VERIFICATION.md).
Original audit statements about unmigrated runtime data are superseded by that record.

Subsequent implementation records: [connection cancellation](CONNECTION-CANCELLATION.md)
and [M1 first increment](MARKET-DATA-FOUNDATION.md), followed by
[recording provenance](RECORDING-PROVENANCE.md). The audit below intentionally
preserves its original inspected revision and findings; those records describe
the later code changes and remaining limitations.

Audit date: 2026-09-16. Inspected application revision: `b651e2e` on
`dev/multi-agent-migration`; application version `0.7.0`. This document describes
the existing implementation, not an implemented target architecture. Proposed
work is in [MIGRATION_ROADMAP.md](MIGRATION_ROADMAP.md).

## Executive assessment

MNQ PILOT is a Python local research application with a source-distributed
JavaScript dashboard and a separate experimental broker Practice runner.
It already has historical startup context, three scalp hypotheses, original
continuation models, tick/candle backtesting, candidate diagnostics and a
14-variant deterministic adaptive paper selector. It does not contain LLM
trading agents, an order book, a unified feature store or funded/live execution.

Preserve the useful components and migrate through verified boundaries. The
highest risks are data provenance, lifecycle races, inconsistent live/replay
state construction, and research/account-mode coupling. Passing the existing
tests is a useful baseline, not certification of broker integration or returns.

The previously observed 0.4.0 mismatch is absent from executable source in this
checkout. Version literals now agree, but there is no central release/build
manifest and old documentation contradicts current behavior. No trading logic
was changed in this assessment.

## Scope and evidence

The audit inspected tracked application modules, launchers, config, UI assets,
all 12 test modules and existing documentation; inventoried ignored runtime
directories and Python cache headers; and traced storage through source schema
and disposable databases. Existing market databases were not migrated, replayed
or modified. Installed third-party environment internals are not application
source. No authenticated market connection or broker order was attempted.

Evidence levels below distinguish code facts, offline reproductions and
unverified deployment/provider behavior. Offline probes used fake transport,
fresh temporary databases and no credentials. Their local reproduction script
is `.local-backups/architecture_audit_probes.py` (ignored, not a product test).
The full suite at this revision contains 158 tests; see the verification section.

## 1. Folder structure

```text
repository root/
  .gitignore                       secrets/runtime exclusions
  AGENTS.md                        permanent engineering guidance (this audit)
  BASELINE-AUDIT.md                 original intake record
  docs/
    CURRENT_ARCHITECTURE.md         this audit
    MIGRATION_ROADMAP.md            proposed work; approval required
  MNQ-Pilot/                       application working directory
    pilot/                         one Python package, 22 .py files
    dist/                          index.html, app.js, backtest.js, style.css
    tests/                         12 unittest modules
    docs/                          existing product/research/build documents
      TEST-STABILIZATION.md        explains previous 21 Windows cleanup errors
      first-backtest/              ignored generated diagnostics
    config.json                    tracked current risk/calendar configuration
    paper-settings.json            tracked current paper preferences
    requirements.txt               tzdata and websocket-client, pinned
    Setup.cmd, Setup-macOS.sh
    Start-Pilot.cmd, Start-Pilot.command
    Connect-Topstep-Data.cmd, Connect-Topstep-Data.command
    Start-Practice.cmd
    data/                          ignored local journals/history/research state
    .venv/                         ignored Windows environment
    pilot/__pycache__/              ignored Python bytecode
  .local-backups/                   ignored local audit tools/logs
```

There is no `pyproject.toml`, package installer, frontend source/build split,
Node dependency manifest, CI workflow, container configuration, database migration
framework or `.gitattributes`. `dist/` must remain tracked: the server directly
serves these hand-maintained assets. There is no minification/bundling step.

## 2. Entry points and module ownership

All paths in this table are relative to `MNQ-Pilot/`.

| File / entry point | Responsibilities and important symbols |
| --- | --- |
| `Start-Pilot.*` | Change to launcher directory, set up platform environment, run `pilot.server`; no credential requirement for offline work. |
| `Connect-Topstep-Data.*` | Setup, then `pilot.launch data`; login/account discovery, then local server. Signing in does not itself start a feed. |
| `Start-Practice.cmd` | Setup, then `pilot.launch practice`; separate explicit broker Practice opt-in. No supplied Mac Practice launcher. |
| `pilot/launch.py:main` | Masked login, process environment, Windows keep-awake, reviewed Practice date/account/confirmation, dispatch. |
| `pilot/credentials.py` | `validate_credentials`, `console_credentials`, `collect_credentials`: input validation; terminal on macOS, Tk with console fallback elsewhere. |
| `pilot/server.py` | `App`, `handler`, `main`: local HTTP, source/session state, historical handoff, feed lifecycle, paper engine, research worker and watchdog orchestration. |
| `pilot/projectx.py` | `ProjectX` REST auth/account/history/order transport; `TradeStream` hand-written SignalR-over-WebSocket trade subscription. |
| `pilot/domain.py` | `Config`, `Print`, `Signal`, `stamp`, `trading_day`, `tick_round`, `plan_trade_checked`: schemas, calendar, constants and continuation sizing. |
| `pilot/sessions.py` | `PaperConfig`, `paper_config`: NY/all/Asia/London paper windows and VWAP anchors. |
| `pilot/market.py` | `Bar`, `Market.update`, `atr`, `value_area`, `levels`, `signal`, `signals`, `snapshot`: tick aggregation, features and original strategy rules. |
| `pilot/scalps.py` | `ema`, `scalp_signals`, `quality_rejection`, `plan_scalp`, `PROFILES`: scalp signals, optional quality veto and sizing. |
| `pilot/engine.py` | `Engine`: simulated account, risk gates, pending entries, fills, exits, state recovery and decisions. No broker endpoint calls. |
| `pilot/practice.py` | `PracticeSession`, `main`: native Practice brackets, account polling, reconciliation, protective stop management. Not an `Engine` execution adapter. |
| `pilot/journal.py` | `Journal`: SQLite WAL events, account/position state, recorded ticks, trades and decisions; explicit close. |
| `pilot/feeds.py` | `read_csv`, `demo_prints`, `write_demo`: tick import and deterministic synthetic examples. |
| `pilot/historical.py` | `read_bars`, `inspect_dataset`, `download_bars`: validation, dataset hashes and daily-window REST history downloads. |
| `pilot/backfill.py` | `prepare_history`, `seed_market`, `area`, `historical_levels`: approximate candle startup state and day/week profile aggregation. |
| `pilot/backtest.py` | `CandleMarket`, `CandleEngine`, `run_backtest`, `candidate_gate`, `summarize`: separate OHLC update/fill policy and tick replay. |
| `pilot/backtest_jobs.py` | `BacktestJobs`: background import/download/export/replay/training, cancellation, dataset/report persistence. |
| `pilot/adaptive.py` | `REGISTRY`, `AdaptiveLab`, `Selector`, `apply_selection`: 14 paper variants, forward-only candidate screening and paper-only switching. |
| `pilot/research.py` | `train_candidate`, `fit`, `predict`, `metrics`, `strategy_summary`: local logistic-regression research and descriptive metrics. |
| `pilot/diagnostics.py` | `outcome_metrics`, `trade_diagnostics`: payoff, R, confidence interval, session/exit groups and rejection summaries. |
| `pilot/analyze_report.py` | `analyze`, `day_bootstrap`, CLI `main`: diagnostics from an existing report; cannot reconstruct alternative price paths. |
| `pilot/cli.py:main` | `replay`, `train`, `demo-data`, `preflight`, `export-ticks`. Uses current-working-directory config/data. |
| `pilot/__init__.py` | Package version literal; not yet the source used by every producer. |

Dependencies: `tzdata==2025.2`, `websocket-client==1.8.0`; most code uses the
standard library, including SQLite, HTTP, threads and logistic fitting. No
Pydantic, pandas, LLM SDK or agent framework is currently required.

## 3. Actual data flow

```mermaid
flowchart TD
  UI["dist/app.js: /api/connect"] --> C["App.connect → ProjectX.select_mnq"]
  C --> W["TradeStream.run: SubscribeContractTrades / GatewayTrade"]
  W --> P["domain.Print: UTC, tick and value validation"]
  P --> R["App.receive: freshness/order checks; Journal.record_print"]
  C --> H["App.begin_history → historical.download_bars"]
  H --> B["backfill.prepare_history → seed_market"]
  R --> Q{"bootstrap?"}
  Q -->|yes| BUF["history_buffer; retain raw recording"]
  BUF --> S["handoff: only prints at/after seam"]
  B --> S
  Q -->|no| E["Engine.on_print"]
  S --> E
  E --> M["Market.update → closed bar → Engine.scan"]
  M --> J["Journal: state / decisions / events / trades"]
  R --> A["AdaptiveLab.submit → 14 separate Engines"]
  S --> A
  A --> SEL["Selector → apply_selection; local paper scalp only"]
  SEL --> E
  J --> SNAP["App.snapshot / Engine.snapshot"]
  SNAP --> POLL["GET /api/state → render every 1.5 seconds"]
```

`App.connect` starts a feed thread. After REST contract discovery it starts
the history worker, then creates the trade stream. `TradeStream.run` refreshes
authentication, opens the market hub with an Authorization header, handshakes
SignalR JSON with record separators, and subscribes to trades. It handles
batched or single `GatewayTrade` events and maps trade type 0/1 to buy/sell,
otherwise unknown. No quote, depth or user-hub subscription exists.

`App.receive` rejects stale/future or decreasing timestamps before recording
and paper processing. Equal timestamps remain valid because distinct trades
can share a timestamp. There is no event ID or reconnect-duplicate detection.
It writes a tick before checking some bootstrap-specific ordering conditions.
The main path runs on the receiving thread under the App lock; disk commits,
indicator calculations and paper decisions therefore affect receive latency.

`TradeStream.run` reconnects after five seconds and resubscribes. `pause_data`
cancels pending paper entries, marks an open trade as gap-affected, replaces
market state and notifies research. Main entries resume only after at least
ten seconds/five fresh observations, then feature warmup and other gates.
Automatic socket reconnect does not invoke a new historical download; manual
reconnect or certain configuration changes do. Stream heartbeat, trade
freshness, feature readiness and history completeness are distinct concepts.

### Historical startup, feature construction and divergence

`App.begin_history` captures a whole-minute cutoff and the next-minute seam.
It fetches 14 calendar days of completed one-minute candles ending at cutoff,
waits until seam, fetches the cutoff-to-seam minute, and validates the result.
Incoming live ticks are buffered concurrently (limit 200,000). History warms
indicators only: it does not generate historical fills. Ticks summarized in
history are omitted from feature updates; buffered ticks at/after seam are
forwarded once. Late subscription, missing tail, disconnect or history error
falls back to observed live warmup. A recovered main position skips seeding.

| Feature / rule | Current live path | Startup / offline difference |
| --- | --- | --- |
| One-minute bars | `Market.update`: close current bar when a later bucket arrives; no empty bars generated. Up to 600 closed bars. | `read_bars` supplies OHLC; `CandleMarket.append_bar` updates its own state. `seed_market` loads a contiguous tail up to 600 bars. |
| VWAP | Sum of received trade price × volume divided by volume since `cfg.vwap_anchor`. Three sampled closed-bar VWAPs needed by signals. | `seed_market` and `CandleMarket.append_bar` separately compute HLC3 × candle volume. Seeded live VWAP is a hybrid estimate, not exact tick VWAP. |
| ATR | `Market.atr`: mean true range over up to 15 closed bars, floor 0.5; no bars returns 5.0. | Shared property, but seeded/candle/live bar populations and resets differ. |
| EMA | `scalps.ema`: recomputed over stored closes, periods 5/9. | Shared function, but startup/gap/session populations differ. No explicit long EMA convergence criterion. |
| POC / VAH / VAL | `Market.value_area`: 70% expansion from highest-volume price, left side wins ties. Pure live bins 0.25. | `backfill.area` duplicates expansion logic. Historical volume is spread uniformly across integer one-point bins; seeded live ticks retain one-point bins. |
| Previous day / week | `Market.refresh_historical_levels` + `backfill.historical_levels`; profiles retained for about 21 days. | Previous day means latest earlier date with available volume, not verified prior scheduled session. Previous week is Monday-to-Monday trading-date aggregation; week-to-date includes current day. |
| Structure | `Market.levels`: prior levels, current area, confirmed pivots, stored-bar extrema. | Seeded prior levels use previous-day/week POC/VAH/VAL; unseeded prior levels use prior session's selected structure. Candle backtests do not reconstruct profile or continuation signals. |
| Order flow | Per-bar classified volume/delta; current-minute footprint by traded price. | Historical candles have zero classified flow. No L2, bid/ask book, OFI, cumulative-delta service, microprice or liquidity tracking. |
| Gaps | App freshness/ordering watchdog and `pause_data`; research has its own queue/gap reset. | `run_backtest` resets on >60s candle gaps or configured tick gaps. CLI `replay` calls `Engine.on_print` directly without that gap-reset wrapper. |

Signal readiness is currently at least ten closed bars and three VWAP samples;
scalps also require ATR at least two points. Insufficient data produces no
signal; the dashboard reports warmup. A newly anchored VWAP needs actual
observations. `ready` does not certify a complete session, order-flow readiness,
or adequate previous-week coverage. Missing data earlier in the anchor interval
can leave a ready but partial VWAP. No dedicated overnight high/low feature exists.

NY VWAP anchors at 09:30 America/New_York; all/Asia at 18:00 New York; London
at 08:00 Europe/London. `trading_day` rolls at 17:00 America/Chicago, equivalent
to 18:00 New York under current zone rules. UTC normalization uses `stamp` and
`zoneinfo`. Paper availability retains a conservative 15:55–18:00 New York
closure, weekends and manually configured holiday/blackout handling. This is
application policy, not a complete exchange-calendar implementation.

## 4. Strategy and simulation flow

```mermaid
flowchart TD
  CB["Completed bar / completed-bar VWAP samples"] --> MS["Market.signals: scalp, continuation or mixed"]
  MS --> SORT["Sort proposals by rule score"]
  SORT --> FILTER["Engine.scan: selected strategies; entry_block"]
  FILTER --> GATE["Quality rejection / optional candidate gate"]
  GATE --> PLAN["Engine.plan_signal → plan_trade_checked / plan_scalp"]
  PLAN --> D["Journal.decision: accepted / blocked / rejected"]
  D -->|accepted| PEND["Pending plan and decision ID"]
  PEND --> FILL["Later eligible print, or next candle open"]
  FILL --> CHECK["Scalp fill-time sizing / validity recheck"]
  CHECK --> POS["Paper position → manage / exit_qty / close_all"]
  POS --> OUT["Trade, fills, fees, net, state and events"]
```

`Market.signal` implements original VWAP continuation (normalized VWAP slope,
pullback and directional close), prior-profile break/retest, and footprint
rejection near prior structure when classified coverage is sufficient. Opposing
delta can veto continuation; scores are rule scores, not learned probabilities.
Stops use the last three closed bars plus 0.5 points. Continuation sizing uses
cost-inclusive risk and an even position for a half exit. TP1 is derived from
configured whole-position gross, followed by structural runner levels; missing
runner structure rejects entry. TP1 exits half, then remaining stops move to
cost-adjusted breakeven and may tighten using ATR. $400 whole-position gross
at TP1 is not $400 realized on the half exit.

`scalp_signals` implements EMA(5/9) pullback, six-bar range breakout and flat-VWAP
sweep/reclaim. It uses closed-bar body, EMA alignment, relative volume, ATR and
optional classified-delta veto. Stops use the last two bars plus 0.5 points;
distance must be 2 points through 2.5 ATR. EMA/breakout profiles target 1.3R,
1.8R or 2.4R gross; reclaim targets observed VWAP. Quality profiles add explicit
VWAP/trend/volume/close-location/stop-distance filters. Exact thresholds remain
in `scalps.py`; none was tuned during this audit.

`plan_scalp` caps planned risk at the lower of $50 and applicable configured
budgets, may allow one contract, and requires at least 1:1 estimated net
reward/risk. Tick scalp entries use a strictly later print within five seconds,
adverse slippage and a fill-time risk/reward recheck. Continuation limits require
trade-through by a tick and remain subject to expiry/invalidated-stop checks.
Targets require trade-through; stops may fill beyond the stop with slippage.
Scalps exit the full position; there is no current scalp time-exit timer.

`Engine.entry_block`, `on_print`, `plan_signal` and the planners share risk
responsibility. Account mode observes daily profit/trade/loss/account limits,
session closure, freshness/manual gates and position exclusivity. There is no
standalone risk-engine interface. Stored config currently has $100 base/$200 max
risk, $400 bot stop, $1,000 platform loss setting, $150 winning-day entry stop,
three trades/two losses per day, $1.50 round-trip fees and two slippage ticks.
These are checked-in simulation assumptions, not certification of a user's
current broker account rules. Calendars are currently empty.

### Research mode today

`Engine.independent_trials` is true only for supported paper/replay sources,
`PaperConfig`, and `paper_session == 'all'`. It substitutes a fresh per-trade
budget and bypasses aggregate profit/trade/loss/floor guards and the 60-second
cooldown. Stops, size caps, sessions, stale-data and manual controls remain.
NY/Asia/London retain account limits; synthetic demo and Practice do not gain
this bypass. This is confirmed by the tests and an offline mode probe.

One pending entry/position slot still exists per engine. Multiple valid signals
can be logged but blocked by an earlier accepted signal. Pre-Signal filters and
`allowed_strategies` can discard proposals before persistence. There are no
counterfactual outcomes for every rejected/overlapping candidate, no MAE/MFE
series and no complete feature store. Thus current fresh-budget trials do not
fulfill the requested independent-candidate research model.

`run_backtest` supports tick replay through `Engine`; OHLC uses `CandleEngine`
with next-bar-open entries, adverse slippage, stop-first ambiguous bars and
bar-close valuation. Candles reject continuation/mixed modes. Reports preserve
gap flags, decisions, costs, source/dataset hashes and evaluation mode. Tick
drawdown samples received ticks; candle drawdown can miss intrabar extremes.
The extra-cost metric adjusts fixed outcomes and is not a fresh stressed replay.

## 5. Broker execution is a separate path

```mermaid
flowchart TD
  L["pilot.launch practice: explicit account/date/enable"] --> V["ProjectX.verify_practice"]
  V --> PS["PracticeSession: empty account and journal preflight"]
  W["TradeStream → PracticeSession.on_print"] --> M["Market.signal: original continuation only"]
  M --> STEP["PracticeSession.step: account/orders/positions polling"]
  PS --> STEP
  STEP --> R["plan_trade + local deterministic guards"]
  R --> SUB["submit: persist intent; one native OCO bracket per target leg"]
  SUB --> PX["ProjectX.bracket / call → Practice broker API"]
  PX --> REC["Poll status and native protection; reconcile actual fills"]
  REC --> EXIT["tighten_stop or cancel_and_flatten; persist session"]
  UI["Dashboard paper controls"] -. no broker control .-> LOCAL["Engine paper positions only"]
```

`verify_practice` requires the explicit local enable flag, intended account ID,
simulated/tradeable metadata and a Practice name, and rejects XFA/Express/Combine/
Live/Funded names. `PracticeSession` requires no current exposure or same-day
activity and refuses an existing session journal. It uses native attached
brackets, no uncertain-placement retry, partial-basket aborts, protection-quantity
checks and one-shot cleanup. Flat confirmation precedes protection removal.
It polls REST rather than subscribing to the user hub. It has no historical
warm-start and initializes `Market()` independently of the dashboard pipeline.

Native bracket behavior, entitlement, fill timing, cancellation races, actual
fees and account policy remain unverified against a real account in this audit.
Do not infer real execution safety from fake-API tests. Dashboard “flatten” cannot
flatten this separate process's broker positions. Funded/live routing is absent.

## 6. Persistence, state and UI

| Location | Content / ownership |
| --- | --- |
| `data/demo.sqlite`, `demo-<time_ns>.sqlite` | Local synthetic engine; fresh demo run creates a separate ledger. |
| `data/shadow.sqlite` | Main account-limited paper sessions, sharing one ledger across NY/Asia/London. |
| `data/shadow-independent.sqlite` | Main all-hours fresh-budget research ledger. |
| `data/adaptive/<digest>/` | Per-variant SQLite journals, `definition.json`, `selection.json`; identity includes contract, settings, registry, selected source hashes and warmup type. |
| `data/history/<contract-hash>.csv` | Latest startup candle snapshot; written after download, not loaded as an incremental startup cache. |
| `data/backtests/` | UUID CSVs, dataset metadata, report/summary JSON, transient import/download/training files. |
| `data/candidate-model.json` | Optional logistic research artifact; offline filter, not automatically deployed. |
| `data/practice-session.json` | Broker Practice intent/exposure/session record; existing file blocks a fresh session. |
| `config.json`, `paper-settings.json` | Tracked mutable risk/calendar settings and paper preferences; HTTP settings writes atomically replace JSON. Credentials are not here. |

`Journal` tables: `events(timestamp,kind,payload)`, `state(key,payload)`,
`prints(timestamp,price,volume,side)`, `trades(id,timestamp,source,net,payload)`,
`decisions(id,timestamp,strategy,status,reason,payload)`. SQLite uses WAL,
`synchronous=NORMAL`, `check_same_thread=False` and an RLock. Decisions contain
Signal features/context but their status/reason is updated through execution;
they are not an immutable decision-event history. Account and position are
separate transactions. There is no explicit storage schema-version protocol.

The initial runtime inventory contained 45 SQLite files and WAL/SHM companions,
downloaded history, adaptive JSON and generated diagnostics. These remain local
and ignored. There is no dedicated rotating log service: HTTP access logs are
suppressed, application events live in SQLite, Practice writes console messages
and session JSON, and many transport errors are generalized. Git is not a
backup for excluded runtime state.

Frontend state lives in JS globals (`state`, `token`, `settingsLoaded`, and
`btState`/`btReport`); there is no frontend framework or localStorage store.
`app.js` fetches `/api/state` every 1.5 seconds and draws bars with canvas;
`backtest.js` polls jobs and draws report equity with SVG. UI uses backend
features; it does not independently calculate trading signals. An optional
browser `modelContext` tool exposes read-only paper status.

`handler` serves four fixed static paths and GET state/session/export/backtest
resources. POST actions include demo/connect/arm/pause/flatten/stop, settings,
session mode, adaptive toggle, candidate training and backtest commands. It
binds loopback, validates Host/Origin, requires a per-process POST token, bounds
bodies and uses CSP/no-store headers. There is no multi-user authentication.
POST token caching in the browser means a server restart can require reload.
`snapshot()` also checks feed staleness, so it is not a purely passive read.

## 7. Version/build mismatch investigation

| Identifier location | Current value / use |
| --- | --- |
| `pilot/__init__.py:__version__` | `0.7.0`; package metadata. |
| `pilot/server.py:App.snapshot` | Literal `0.7.0` emitted through `/api/state`. |
| `pilot/server.py:handler.do_GET` | Separate literal `0.7.0` in `/api/export`. |
| `pilot/backtest_jobs.py:BacktestJobs.run` | Separate report-version literal `0.7.0`. |
| `dist/app.js:render` | Checks `s.version !== '0.7.0'`; mismatch message's “Expected” is the frontend expectation. |
| `dist/index.html` | Initial sidebar label `v0.7.0`, overwritten by state rendering. |
| `dist/backtest.js:renderBacktest` | Displays saved report version; does not negotiate compatibility. |
| `tests/test_adaptive.py:WorkerTests.test_frontend_and_server_versions_match` | Checks package/frontend/state literal agreement and absence of “Expected 0.4.0”; does not cover all report/export/HTML literals. |
| `scalps.VERSION`, adaptive identity | `scalp-2-no-timer`, `adaptive-1-no-timer`: strategy/research identity, not app version. |
| SignalR handshake | Protocol version 1; unrelated to release version. |
| README/build/research history | README/BUILD-STATUS still describe 0.4; older scalp docs mention timers/account policies no longer universally applicable; UPDATE describes 0.7. |

**Root cause established from code:** the visible warning is emitted by frontend
JavaScript comparing backend-reported version with its own literal. The backend
does not check a frontend version. An “Expected 0.4.0” warning therefore came
from older frontend code (or an older message implementation), not the current
`app.js`. `README-UPDATE.md` records an earlier dashboard packaging defect.
Manual replacement can leave mixed Python/static releases, and an already-running
Python process keeps imported code while serving newly replaced assets from disk.

**What cannot be established retrospectively:** the exact files, process and
browser cache present during the earlier incident are unavailable. A stale page,
an old process serving another directory, and mixed file copies remain plausible
incident mechanisms. There is one application source/static tree in this
workspace and only this MNQ-named sibling directory in the immediate Desktop
scan; this is not a whole-computer duplicate-installation search.

The current server sends `Cache-Control: no-store` for all responses, and there
is no service worker/cache manifest. An already-open page can still execute its
previously loaded script; historical cache behavior is unknown. Nineteen local
Python cache files exist; three (`server`, `journal`, `backtest_jobs`) had stale
timestamp headers after stabilization. Matching source files exist, so normal
Python cache validation invalidates them. They are ignored/untracked and are
not evidence of an obsolete executable build taking precedence.

There is no build pipeline that generates shared version metadata or an atomic
release package. Repeated literals and manual folder replacement are the systemic
weakness. No version string was patched during this audit.

## 8. Findings, technical debt and migration risk

| ID / priority | Evidence and consequence | Proposed treatment |
| --- | --- | --- |
| F1 High, reproduced | `App.connect` can finish contract lookup and start a new `TradeStream` after `App.stop` ran while `self.stream` was still None. Offline probe: App stop event true, new stream stopped false, stream run invoked. Main paper engine stays disarmed; no broker orders were involved. | Lifecycle state machine/generation token; cancellation checked after blocking operations; regression before refactor. |
| F2 High, confirmed schema gap | Main raw ticks lack contract ID, event/receive ID/time, connection epoch and gap metadata. Source-mode filenames are reused when active contracts change; recorder export cannot establish one-contract provenance. | Versioned event envelope and per-contract datasets; do not guess identity for legacy rows. |
| F3 High, confirmed capability gap | Independent research is tied to `session='all'`, still serial per engine, and omits outcomes for blocked candidates. NY research cannot independently bypass account limits. | Separate evaluation policy, session policy and candidate observation engine; retain realistic account simulation. |
| F4 High, confirmed semantic divergence | Tick `Market`, historical `seed_market`, candle `CandleMarket`, App gaps, adaptive gaps and CLI replay construct/reset state differently. Seeded profiles use different bins from pure tick profiles. | Characterization fixtures first; shared feature state with explicit input basis, not silent numeric replacement. |
| F5 High, design/coverage gap | `ready` measures local warmup only; startup cache is write-only; reconnect drops history and performs no delta backfill; session/profile coverage is not certified. | Separate feature readiness/completeness/freshness and verified incremental bootstrap. |
| F6 High for future broker work | Paper and Practice implement different execution/account models; Practice uses polling, limited reconciliation and a one-session floor. User-hub events/native broker behavior have no real integration validation here. | Preserve restrictions; fault-injection and supervised Practice certification before any extension. |
| F7 Medium, confirmed | Multiple app version literals, no release manifest, old docs/UI copy; version guard only returns from rendering and does not disable existing action handlers. | Single release identity and compatibility smoke checks; atomic deployment, not a cosmetic string patch. |
| F8 Medium, reproduced | `Market.update` clears `current` on trading-day change before minute rollover can clear `footprint`. The first new-session tick leaves the old price's footprint until the next bar transition. Profile itself resets correctly. | Session-reset regression and narrowly scoped fix; current strategy uses bar delta, so do not claim this changes entry signals. |
| F9 High for reproducible research | Legacy CLI replay lacks job-runner gap resets; `/api/train` and CLI training can pool different strategies/periods with less scope metadata than report training. No full walk-forward runner, feature store, MAE/MFE or immutable promotion manifest. | Consolidate research entry paths behind explicit experiment and schema identities. |
| F10 Medium, architectural | Journal queries scan all trades during frequent snapshots; synchronous per-print recording and 14 worker journals add I/O. Backtests accumulate rows/results in memory. No measured latency budget. | Measure throughput/queue age, then batch/paginate without losing event order. |
| F11 Medium, inspected lifecycle debt | `App.close` exists after stabilization but `main` still relies on process exit and a daemon watchdog; stop does not join all workers. `AdaptiveLab` construction and exceptions during its final save can leave partially opened journals. | Explicit process/resource owners and failure-path coverage; do not close DBs under active callbacks. |
| F12 Medium, provider-limit risk | REST call spacing is per client at 0.15s; this alone does not enforce the documented non-history quota. History has its own delay, but clients do not share a limiter and no 429 backoff policy exists. | Shared category-aware quota handling; read retries only under a defined policy, never blind order retries. |
| F13 Medium, persistence risk | Tracked settings are modified at runtime; code-only rollbacks may revert intended settings. Account/position state lacks one transaction boundary, and trades/events/state are not crash-atomic. | Explicit config provenance and versioned transactional persistence plan with rollback backups. |

F1 reproduction: block a fake `select_mnq`, call `app.stop()`, release the
lookup, then observe fake `TradeStream.run` executing. F8 reproduction: feed
23000/10 buy at 19:00 UTC and 24000/1 sell at the next 22:00 UTC session boundary;
the footprint contains both prices while the session profile contains only 24000.
These probes confirm narrow defects; they were not added as production changes.

Duplicate logic includes `Market.value_area`/`backfill.area`, HLC3 accumulation
in seeding/candle replay, three gap-reset paths, and metrics in `research`,
`diagnostics`, `backtest`, and `adaptive` with differing inclusion policies.
Some differences are intentional; extraction must preserve those policies.

Likely dead/legacy code includes unused `Market.rth_day`, unused imports, and
the retained `max_hold_seconds` field despite all current profiles setting it
to zero and no executor consuming it. Diagnostics for old timed exits remain
useful for historical reports. Do not delete compatibility fields or old report
readers solely because current production paths do not populate them.

Research selection already changes future local-paper scalp strategy/profile
when flat, after discovery and forward gates; it is not an LLM and never changes
broker policy. It requires 100 trades/20 days for discovery, then 50 new trades/
10 days for a forward trial; profitability/cost/drawdown/concentration gates
apply. Demotion monitors post-promotion outcomes. These are screening rules,
not statistical proof. The optional logistic model is a separate 60/20/20
chronological experiment on filled, non-gap trades, not full walk-forward work.

## 9. Verification and platform boundaries

| Test module | Tests | Main coverage |
| --- | ---: | --- |
| `test_core.py` | 37 | Risk/plans, paper execution, calendar, broker transport guards, candidate fitting. |
| `test_scalps.py` | 22 | Signals, fills, costs, recovery and preferences. |
| `test_backtest.py` | 22 | OHLC ordering, datasets, history windows, jobs and candidate gates. |
| `test_history_startup.py` | 14 | Seed arithmetic, handoff, gaps, profiles and independent variant warmup. |
| `test_diagnostics.py` | 10 | Metrics, experiment profiles, Mac login path. |
| `test_adaptive.py` | 9 | Discovery/validation/demotion, queue/persistence, version agreement. |
| `test_login.py` | 9 | Credential validation and sanitized errors. |
| `test_practice.py` | 8 | Fake broker baskets, protective orders and uncertain cleanup. |
| `test_resources.py` | 8 | Explicit connection close and export failure paths. |
| `test_server.py` | 7 | Local HTTP/static/API guards and config persistence. |
| `test_sessions.py` | 7 | Sessions, DST, risk/account switching and overnight ticks. |
| `test_independent_trials.py` | 5 | Fresh budgets, aggregate-limit bypass and retained per-trade protection. |

The full Windows suite was rerun for this audit on 2026-09-16: 158 passed,
zero failed, zero errored, zero skipped (6.893 seconds). The ignored local log
is `.local-backups/architecture-audit-tests.log`.
Tests exercise synthetic fixtures and mocked integration. Gaps include the
real WebSocket protocol/reconnect state machine, stop/connect races, contract
roll provenance, complete startup coverage, cross-path golden feature parity,
crash/restart atomicity and native broker acceptance. No coverage percentage is
claimed. macOS runtime validation and browser visual testing were not performed.

Python 3.11+ is required. The existing environment is Windows Python 3.12.10.
Use separate `.venv` / `.venv-macos`; shell launchers relocate to their own
directory, but direct CLI and Practice module invocations depend on cwd.
`server.ROOT` uses the source path. The tracked Mac scripts are mode 100644;
invoke with `bash`. Shell contents are LF; no `.gitattributes` enforces that on
future clones. Code hashes use raw file bytes, so line-ending changes can alter
experiment identities without semantic changes. No case collisions or invalid
cross-platform tracked filenames were found. OneDrive is a deployment-location
concern for active SQLite/WAL files; no corruption is inferred or diagnosed.

## 10. Git and external integration evidence

`main` and annotated `pre-migration-v0.7` preserve `c2f2db9`; the development
branch preserves stabilization at `b651e2e`. `origin` is the private
[Vincent911S/MNQ-PILOT repository](https://github.com/Vincent911S/MNQ-PILOT).
No branch was renamed, no tag moved, no history rewritten and no automatic
merge to main occurred. This audit does not equate original main with the
newer test-stabilized development revision.

The current ProjectX documentation confirms a historical OHLCV endpoint with
a 20,000-bar per-request cap and a partial-bar flag. It does not establish exact
historical trade-at-price or depth reconstruction from those candles.
[ProjectX Retrieve Bars](https://gateway.docs.projectx.com/docs/api-reference/market-data/retrieve-bars/).

The market hub documents separate quote, trade and depth subscriptions, and
the user hub account/order/position/trade events. The current app subscribes
only to market trades. Documentation alone does not prove the user's depth
entitlement, complete depth bootstrap semantics or historical depth availability.
[ProjectX real-time documentation](https://gateway.docs.projectx.com/docs/realtime/).

Documented quotas are 50 history requests/30 seconds and 200 other requests/60
seconds; exceeding them can return HTTP 429. These inform the proposed limiter,
not a change to execution in this audit.
[ProjectX rate limits](https://gateway.docs.projectx.com/docs/getting-started/rate-limits/).

Root project guidance uses `AGENTS.md`, which Codex reads as project instructions;
this is engineering guidance, not an application runtime component.
[OpenAI AGENTS.md documentation](https://learn.chatgpt.com/docs/agent-configuration/agents-md).

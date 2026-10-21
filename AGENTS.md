# MNQ PILOT engineering instructions

## Shadow quote recovery approval - October 20, 2026

The user approves correcting transient shadow timing failures and obtaining a
complete fresh shadow lifecycle, preserving all prior runs and existing limits.
Shared `shadow-quote-gap-v1` records stale-side quotes as price-free gap markers:
no stale fills, no gap-era entries. Flat accounts resume only on fresh quotes;
exposed orders/positions remain permanently censored and cannot qualify for
Practice acceptance. Ten-second source loss, malformed timing/identity and
session faults still stop. No broker guard, sizing or risk-limit change, automatic
restart, old-run repair or Practice arming is authorized. Use fresh matching-code
market-only evidence; synthetic lifecycle tests are not real-market acceptance.

## New shadow entry window - October 14, 2026

The user explicitly approves a new bounded shadow-only entry window tonight,
with existing sizing/loss/attempt limits and all prior data preserved. Verify
prior same-session accounts have no spent attempts/losses or unresolved positions
before starting an independent experiment; this is not automatic fault recovery.
Do not erase failed/censored outcomes. Keep the 120-minute duration and all
existing protection rules. No broker orders or recurring window resets approved.

## Explicit empty stale-source recovery - October 13, 2026

The user approves investigating the stopped feed and restoring collection/shadow
while preserving risk limits and prior data. A manual, explicit recovery may
continue a same-session SOURCE_STALE predecessor only when every variant is
uncensored and has zero attempts, fills, orders, positions, losses and P&L.
Retain its final reason and hashed evidence; inherit the original risk deadline.
Use a separate source segment without reconstructing the missing interval. No
automatic reconnect, traded-account recovery or fresh within-session budget is
authorized. An expired inherited entry window remains expired.

## Startup history publication repair - October 13, 2026

The user approves fixing the startup candle gap while preserving collection and
existing risk limits. Completed-history bridge v2 may make up to four requests
for the same closed interval at 2/10/30/60 seconds after its close, retrying only
empty or valid incomplete responses. Preserve each attempt and true availability;
never backdate repaired data, alter source receipts, reset SIM risk clocks or
blindly reconnect the running collector. This supersedes the earlier single-fetch
restriction only for this bounded repair. Existing running processes require a
controlled future launch to load it; do not start a competing authenticated feed.

## Continuous market-only collection and shadow simulation - October 13, 2026

The user approves continuous market-data collection and ongoing native shadow
simulation so positions can be followed through exit, plus order-flow research
data. Use the opt-in rotated collector and streaming native observer described
in `docs/CONTINUOUS-RESEARCH.md`. Preserve one connection/source identity across
file rotations, complete-message boundaries, immutable hashes and bounded disk
usage. Do not silently reconnect across gaps, reset simulated account limits,
delete old recordings or arm Practice. Existing risk/entry-window limits remain;
live simulation is provisional and cannot itself authorize broker execution.

## Combined Practice buildout approval - October 12, 2026

The user approves the full isolated Practice execution buildout for Kronos and
the Qwen analyst team. Their typed inputs feed a deterministic decision agent,
then unchanged account risk checks and the existing broker execution manager.
LLMs have no broker tools. Keep combined shadow evidence and explicit local
account/contract arming gates; existing manifests cannot arm the new strategy.
Preserve account history, limits, one owner and uncertain-outcome stops. The user
also approves a single completed-history fetch after the startup candle closes
to repair its partial live counterpart, with immutable availability provenance.
The user independently disabled Smart App Control; the agent did not change OS
security settings. Native import must still be checked, never assumed.

## Combined learned shadow approval - October 12, 2026

The user approves integrating Kronos, Qwen and Nautilus toward Practice trading,
testing the combined strategy in shadow first and retaining existing risk limits.
Implement the frozen research protocol in `docs/COMBINED-SHADOW.md`, including
bounded public strategy discovery and retained candidate/ablation evidence.
Internet claims and model outputs cannot automatically change active policies,
risk, weights or broker behavior. Keep orders disabled; native simulation and
independent shadow evaluation precede exact local Practice arming. Do not bypass
Windows application-control protections to make optional research dependencies run.

## Continuous advisory display approval - October 12, 2026

The user approves continuous local Qwen monitoring and a compact market/agent
view, with classified buy/sell pressure over the last 60 seconds displayed as
observed volume shares, not forecast probabilities. Use shared ready metrics;
withhold percentages for stale, missing or incompletely classified windows.
Keep Qwen opinions separate from measured pressure. The continuous v2 local
profile reviews new completed-candle evidence no faster than once per minute,
serially, with retained reservations and bounded daily local inference resources.
This does not extend the collector's duration or enable trading. See
`docs/LIVE-ADVISORY-TEAM.md`. Prior post-run-only wording is superseded only for
this explicitly approved observational live advisory service.

## Approved live advisory team - October 12, 2026

The user authorizes automatic local Qwen market-direction/entry-condition
commentary from fresh market-only data, role debate and actual dashboard activity.
Astra High was confirmed for concurrency/integrity design. This extends the prior
post-run-only restriction only for an isolated, observational live advisory mode.
No broker tools, trading changes, strategy promotion or model weight updates.
One shared serial dispatch lock, separate capped automatic budget, frozen prefix
evidence, freshness/cancellation and retained outcomes are required. Independent
role prompts share one model; agreement is not independent expert confirmation.
See docs/LIVE-ADVISORY-TEAM.md. Continuous collection needs recording rotation
and remains a follow-up; do not silently remove existing capture limits.

## Approved local research supervisor - October 11, 2026

The user approves a TradingAgents-inspired analyst/debate/manager supervisor
alongside Kronos and Nautilus, with cohesive MNQ UI evidence. They explicitly
approve downloading and setting up Ollama and Qwen locally. Keep this layer
post-run research only: no broker tools, automatic strategy/risk changes, paid API
activation or live promotion. Preserve model/source/code digests, failed calls,
bounded serial dispatch, independent validation and existing session collection.
Prior-review memory is an unvalidated proposal, not a learned profitable policy.
See docs/TRADINGAGENTS-SUPERVISOR.md. Existing Practice gates remain intact.

## Approved learned research upgrade - October 11, 2026

The user approves Kronos learned-strategy research and an isolated Nautilus offline
prototype, continuing session collection while leaving live trading unchanged.
Astra High was selected for methodology/integrity review. Use the separate optional
research environment and pinned assets; keep heavyweight dependencies out of the
normal app. Preserve chronological availability, failed trials, source hashes and
simple baselines. Frozen forecast inference is not fine-tuning, trading P&L, alpha
or promotion. TradingAgents has been requested for assessment, not service/broker
activation. See docs/LEARNED-STRATEGY-RESEARCH.md and
docs/TRADINGAGENTS-ASSESSMENT.md. Existing Practice gates remain intact.

## Updated model routing - October 8, 2026

Use GPT-6 Sol as the default for normal implementation, UI, tests, documentation
and Git, superseding older GPT-5.6 Sol defaults. Use GPT-6 Astra Low or higher
for architecture/acceptance responsibilities; Astra Medium or higher for research
methodology, data integrity, concurrency and execution/risk boundaries. Sol High
is not a substitute for an Astra-required task. The lead controller chooses the
lowest-cost capable model per task; this is not a blanket Astra minimum for all
subagents. Use Astra Low when its judgment is needed, Sol when sufficient, and
specialization only where it adds value; no routine multi-agent overhead.

## Approved order-flow/neural workspace - October 8, 2026

The user approves the four phases in docs/ORDERFLOW-NEURAL-WORKSPACE.md through
implementation, verification and feature publication, without per-increment stops.
Include a cohesive local chart workspace, traded-volume footprints/profiles and
evidence-based liquidity levels. Never identify institutions from anonymous depth.
Neural challengers may train/evaluate in research; live promotion, paid data/service
activation and exact local Practice arming remain explicit gates. Preserve existing
account limits, strategy behavior, runtime evidence and fail-closed execution.

## Approved bounded overnight Practice profile - October 6, 2026

The user approves six total attempts per trading day and a maximum six-hour run
for a separate Practice-only overnight experiment. This supersedes the earlier
keep-current-limits/supervised-first restriction only for this explicitly approved
profile. Continuous post-fix provider management remains unverified; do not claim
certified unattended operation. Preserve all prior attempts, losses and P&L.
Keep 5–10 MNQ, $250 planned risk, $1,000 daily loss, two-loss stop, $1,500 objective,
$200 drawdown reserve, native brackets, one account owner, 10-minute maximum hold,
15-second entry expiry, source/account approval, local confirmation, freshness,
session rollover and uncertainty stops. No order retry or automatic restart.
Use separate disarmed overnight manifest/launchers; standard profiles remain
three attempts/two hours. See docs/PRACTICE-OVERNIGHT-PROFILE.md.

## Practice reliability gate - October 6, 2026

The user explicitly retains current limits until a full trade is managed
successfully. Fix unintended post-entry stops and return to scanning after normal
verified exits, but preserve all genuine uncertainty/account/session stops. This
does not approve six attempts, a six-hour run or unattended activation. Do not
reset used attempts to obtain more trades. See docs/PRACTICE-ENTRY-VISIBILITY.md.

## Approved three-candidate Practice experiment — October 5, 2026

- The user authorizes the frozen Band 2.5R short, EMA30 both-directions and
  Channel10 short candidates to scan together in an isolated Practice experiment.
  One deterministic account owner locks before entry dispatch and releases only
  after verified flat/terminal-order reconciliation. Opposing eligible signals
  skip the batch; agreeing signals use fixed Band > EMA > Channel priority.
  Discard suppressed signals, never queue them for later execution.
- Preserve shared limits: 5–10 MNQ, $250 planned risk, $1,000 daily stop,
  $1,500 objective, three entries/two losses per day, and existing overall
  drawdown/reserve, freshness, protection and uncertainty restrictions.
- The same user authorizes historical warm-start rather than waiting for live
  candles: bounded 90-minute completed OHLCV request, continuous same-session
  tail, fixed history/live boundary, no historical/catch-up orders. EMA needs
  60 candles; incomplete history must not be labeled ready.
- See docs/PRACTICE-TEAM-WARM-START.md. This changes only the explicitly approved
  Practice experiment; it does not promote strategies or authorize funded/live
  trading. Keep the running single-candidate process undisturbed. New team
  launches use a separate disarmed manifest, read-only verification and current
  local execution consent; prior single-candidate arming cannot expand itself.

## Scope and repository orientation

- This is an existing application. Treat the checked-out code and preserved Git
  history as authoritative; do not rebuild it from scratch.
- The Git root contains this file and `docs/`. Application code, launchers,
  configuration, static assets and tests are inside `MNQ-Pilot/`.
- Read `docs/CURRENT_ARCHITECTURE.md` and `docs/MIGRATION_ROADMAP.md` before
  migration work. Distinguish inspected behavior from proposals and assumptions.
- The initial assessment authorizes documentation only. Begin a major migration
  phase or production-sensitive trading change only when the user approves its
  concrete scope. Continue already-authorized work without repeated permission.

## Phase-level development cadence

- October 4, 2026: the user approves 5–10 MNQ and $250 maximum planned risk per
  trade for the isolated Practice candidate experiment, with profit around $500
  or the existing risk/reward ratio. Version v4 retains the frozen ATR stop and
  2.5R target; do not widen the stop or force a $500 target. Include quantity-scaled
  costs, preserve the $1,000 daily stop and other account limits, and skip entries
  when five contracts cannot fit. This supersedes the older one-MNQ envelope;
  exact local execution arming remains required. No production strategy changes.

- October 4, 2026: the user explicitly raises the isolated Practice candidate
  experiment's daily loss stop from $300 to $1,000. Version this as v3 and retain
  all prior run policies. This is a net loss from trading-day starting balance,
  including marked open P&L/costs, not a new peak-to-trough daily trailing rule.
  Other sizing, entry/loss-count, overall drawdown/reserve and execution approval
  restrictions remain unchanged. Do not treat the budget amendment as arming.

- October 4, 2026: the user approves implementation of the bounded Practice
  candidate experiment and consolidated operations dashboard under
  docs/PRACTICE-CANDIDATE-EXPERIMENT.md, including persistent run evidence and
  cross-run analysis. Astra High was selected for execution/state review.
  Keep the new runner disarmed until the authenticated read-only preview,
  prior-evidence reconciliation and current exact envelope are approved locally.
  General implementation approval is not account arming. Retain all outcomes;
  learning produces versioned review proposals, never automatic retuning,
  increased risk, candidate promotion or funded/live activation. Publish this
  feature branch without merging. Existing production behavior stays unchanged.

- October 4, 2026: the user authorizes isolated live-data forward paper testing
  of the eighteen frozen research candidates. See docs/FORWARD-PAPER-TESTING.md.
  This permits a bounded market-data-only collector, shared signal/tick-paper
  execution, receipt-aware replay, tests, documentation and feature publication.
  It does not authorize broker orders, candidate retuning/promotion, autonomous
  Practice trading or the remaining broader Visual Desk phases. Preserve every
  run, including zero-trade, incomplete and censored observations.
  The user's subsequent start-now instruction authorizes an explicitly labeled
  extended-session paper experiment using the existing all-hours preset; keep
  account limits and unavailable opening/VWAP history gates intact. Do not pool
  its outcomes with NY-only baseline evidence as an identical experiment.

- October 3, 2026: the user explicitly approves new offline strategy-family
  research and thousands of parameter trials within MNQ PILOT. See
  docs/STRATEGY-SEARCH.md. This permits bounded research implementation, tests,
  documentation and feature-branch publication, not live parameter/strategy
  replacement, broker activation or automatic promotion. Preserve every trial
  and failure; label unknown-provenance/exposed data as exploratory and keep
  development selection separate from later evaluation. No neural training or
  statistical edge claim is implied by a profitable grid result.

- October 3, 2026: the user authorizes official TradingView MCP connection in
  local Codex and interactive TradingView-library charts alongside the agents.
  Keep MCP credentials outside Git and chart data under existing provenance and
  archive isolation. This does not activate broker or standalone M7 services.
  Selected future research target: Topstep $50K Trading Combine followed by
  Express Funded Standard payout modeling (five non-consecutive $150+ net winning
  days). Freeze the full applicable dated rules before implementing that model.
  See docs/TRADINGVIEW-INTEGRATION.md for completed integration and pending checks.

- October 2, 2026: Phase 2 is now authorized for implementation as a master
  dashboard with an interactive agent/node network, chart-linked inspectors,
  evidence timeline, applicable metrics and archived playback. The user also
  explicitly approves the initial observational sentiment and strategy Monte
  Carlo methods defined in docs/VISUAL-DESK-PHASE2.md. These do not change trading
  or establish alpha. No external news service, neural model, or broker activation
  is implied. Future quantitative method changes must retain versioned provenance.

- October 2, 2026: the user approves Visual Trading Desk phases 1-3 under
  docs/VISUAL-TRADING-DESK-PLAN.md, through implementation, tests, documentation
  and feature-branch publication. Phase 1 integrates an observational agent
  runtime/activity record; phase 2 adds chart-linked operations UI; phase 3 adds
  bounded M7 AI research. Report and stop at each phase boundary. This supersedes
  earlier stop-before-M7 instructions only within this approved scope. Phases
  4-6 remain proposed, not authorized. Preserve existing strategy/risk/order
  behavior; no broker activation, new order test, production promotion or
  external paid AI service activation is implied. Practice certification and
  all preserved evidence remain separate.
- The same approval includes a Phase 3 News and Market Context Agent for ongoing
  news/current-event monitoring and sector/equity sentiment judgments. Use bounded
  polling, source/availability provenance and typed uncertainty. Initially these
  assessments inform research/supervision only; they do not change trade selection
  or risk. See the plan for source, cost and historical-leakage requirements.

- September 28, 2026: the user authorizes Practice integration/certification after
  M6. Begin with read-only provider evidence. Present the exact bounded account,
  contract, size and stop conditions for approval before the first order test,
  as agreed in the explanation. Preserve all trading/risk rules and backups;
  stop before funded/live activation or M7. See docs/PRACTICE-CERTIFICATION.md.

- September 28, 2026: M6 research platform is authorized through implementation,
  tests, documentation and feature-branch publication. Stop before M7. Keep the
  new broker adapter disabled/unwired; Practice integration and certification
  remain a separate approval gate. Research cannot change production behavior.

- September 28, 2026: the user authorizes M5 risk/execution boundary extraction,
  offline durable-intent/reconciliation infrastructure and fault testing under
  docs/M5-RISK-EXECUTION.md, through documentation and feature-branch push.
  Stop before M6. No broker activation or authenticated Practice run is authorized.

- September 28, 2026: the user authorizes M4 deterministic decision arbitration
  under the roadmap and docs/M4-DECISION-ENGINE.md, through verification,
  documentation and feature-branch publication. Stop before M5; preserve all
  production strategy/risk/order behavior and empirical-depth restrictions.

- September 28, 2026: the user authorizes M3 typed agent interfaces as defined
  in the roadmap and docs/M3-AGENT-INTERFACES.md. Continue through this phase's
  implementation, verification, documentation, commits and feature-branch push;
  stop before M4. Preserve M2 empirical labels and existing trading behavior.

- The user authorizes completion of M2 as a phase. Continue its routine design,
  implementation, debugging, research, testing, documentation, commits and pushes
  without stopping for approval between increments. Earlier per-increment stop
  instructions in historical reports are superseded by this rule.
- At each phase completion, provide a phase report, update SESSION-HANDOFF.md
  and the roadmap, verify tests and Git state, then stop before the next phase.
- Pause only for a genuine external blocker, required local credentials/setup,
  unresolved safety/architecture decision outside approved scope, or reasoning
  escalation. Do not weaken acceptance criteria to label a phase complete.
- Preserve trading/strategy/risk/order behavior unless explicitly authorized.
- September 25, 2026: the user authorizes an explicit empirical M2 depth policy
  based on preserved captures, without waiting for provider clarification.
  Label assumptions and empirical research readiness separately from verified
  provider capabilities; never fabricate snapshot completeness or exchange
  continuity. Preserve strict mode and fail-closed recovery. This authorizes
  observational feature calculations, not activation in trading decisions.
  Provider confirmation remains a follow-up for production assurance, not a
  blocker for this bounded empirical engine scope.

## Reasoning-level assessment before each increment

- Before beginning any new increment, evaluate its expected reasoning complexity
  and tell the user whether Astra Low is sufficient or Astra Medium or higher
  is recommended. Make this assessment before implementation or delegation.
- Astra Low is sufficient for routine acceptance reviews, scoped implementation
  planning, straightforward architecture continuity, and normal integration checks.
  State this explicitly and proceed normally within the authorized scope.
- Recommend Astra Medium for major architecture changes, concurrency/state
  integrity, replay/live parity, difficult provider behavior, order-flow engine
  design, database integrity, execution/risk boundaries, or hard debugging.
- Recommend higher than Medium only when Medium is clearly insufficient.
- Do not silently proceed with a higher-complexity increment under Astra Low.
  If Medium or higher would materially improve reliability, stop before that
  work and notify the user of: (1) why the increment is more complex,
  (2) the risks that justify escalation, and (3) the minimum recommended reasoning
  level. Wait for the user to resolve the escalation before proceeding.
- A recommendation does not change the active model or reasoning setting; do
  not claim a setting was changed unless it was actually changed and verified.
- Preserve the user's credit-efficiency policy: prefer Sol directly for normal
  implementation, tests, documentation and Git; use cheaper models for mechanical
  work. This assessment does not require Astra orchestration or additional agents
  for every task. Reserve Astra design/review for work that benefits from it.

## Safety

- Never expose API keys, tokens or secrets in output, code, commits, logs or URLs.
  Never commit `.env`, credential files, runtime databases, market recordings,
  logs or caches. Review staged content and `.gitignore` before publishing.
- Never let an LLM directly submit broker orders. Model outputs are untrusted
  research proposals or typed observations, not executable commands.
- Any future live execution must pass deterministic validation, risk checks,
  account/mode authorization, freshness checks and an explicit execution adapter.
- Do not automatically change live risk limits, enable live trading, or weaken
  Practice/account restrictions. Live trading requires explicit configuration
  and user authorization; development defaults to offline, shadow or paper mode.
- The dashboard controls local paper positions only. The separate experimental
  Practice runner can send broker API orders to a verified Practice account.
  Do not start it or authenticated broker integration tests as routine validation.
- Preserve stop, target, sizing, stale-data, account and session safeguards.
  Preserve native protection during uncertain order outcomes; do not blindly
  retry mutations or treat an order ID as proof of a fill.
- Do not silently alter signals, strategy parameters, risk rules, entry/exit
  semantics or execution behavior while doing infrastructure/refactor work.

## Architecture

- Prefer small modules with clear ownership. Separate market data, features,
  strategy, decisions, risk, execution, persistence, research and UI incrementally.
- The fast path is deterministic Python and must not wait for an LLM or research
  job. The slow AI layer may propose experiments and explain results, never
  directly modify production strategies or promote itself.
- Reuse shared feature implementations in live, replay and backtest where
  possible. Do not duplicate calculations. Explicitly label unavoidable OHLC
  approximations and execution-model differences; candles are not trade prints.
- Important outputs must be structured and typed. Prefer existing dataclasses
  or justified Pydantic schemas; do not add dependencies without a concrete need.
- Carry contract identity, event/receive times, schema/config/code versions,
  units, data quality and provenance through new message boundaries.
- Define connection/thread ownership, cancellation and cleanup. Close SQLite
  explicitly; its transaction context manager does not close its connection.
- Never infer missing order flow or zero-valued features from unavailable data.

## Research

- Keep independent candidate research separate from realistic account simulation.
  Never remove account protections to obtain a larger research sample.
- Log all candidate signals, including rejected candidates and reasons. Record
  feature state at signal time and retain MAE/MFE where the data permits.
- Keep immutable candidate observations separate from later outcomes and mutable
  order state. Never use future bars/features in a past decision.
- Track net expectancy, profit factor, average R, drawdown, costs, slippage and
  regime/session performance, not only win rate. Record sample sizes and exclusions.
- Validate strategy changes out-of-sample with chronological, leakage-aware
  replay and forward shadow evidence. Preserve failed experiments and holdouts.
- A single profitable or losing session is not grounds for production changes.
  Replaying a dataset does not add independent evidence; overlapping trials and
  correlated variants are not independent samples.
- Promotion requires a documented validation process, reproducible artifacts,
  explicit approval for production activation, monitoring and rollback.

## Development, verification and Git

- Before substantial changes, inspect status/diff and establish a recoverable
  commit/tag and a scoped branch. Preserve user changes and backward compatibility
  where practical. Explain breaking changes; never silently remove functionality.
- Keep `pre-migration-v0.7` unchanged. `main` initially preserves the original
  baseline; `dev/multi-agent-migration` contains test stabilization and future
  reviewed development. Do not automatically merge experimental work into `main`.
- Prefer small verified migrations. Do not rewrite published history or force
  push. Push only within the user's authorized publishing scope.
- Git excludes runtime data. Before changing its schema or storage, make and
  verify a consistent separate backup; never use `git clean -fdx` here.
- Add tests for important changes, including failure paths and portability.
  Use synthetic inputs, mock broker transports, temporary storage and explicit
  resource cleanup. Do not suppress cleanup errors to obtain passing tests.
- Run commands from `MNQ-Pilot/` unless a command explicitly targets the Git root.
  Windows suite: `& ./.venv/Scripts/python.exe -B -m unittest discover -s tests -v`.
  macOS suite: `./.venv-macos/bin/python -B -m unittest discover -s tests -v`.
- Python 3.11+ is required. Use `Setup.cmd` or `bash Setup-macOS.sh` when an
  environment must be created; do not copy environments between operating systems.
- Preserve path case, use `pathlib`, keep shell scripts LF, and invoke macOS
  `.command` scripts with `bash` until executable permissions are deliberately set.
- `MNQ-Pilot/dist/` is required source-distributed UI code, not disposable output.
  Keep backend/frontend/version checks consistent when changing releases.
- Report changed files, tests passed/failed/errored/skipped, material limitations
  and whether trading behavior changed. Separate confirmed bugs from hypotheses.

## Code Review Rules

- Flag broker access from UI/LLM/research code, silent risk-limit changes,
  research-mode settings leaking into account execution, and retry of uncertain orders.
- Flag missing contract identity, incomplete warm-start coverage claimed as ready,
  invented order-flow features, look-ahead, mislabeled evaluation modes and leakage.
- Flag source/feature drift between live and replay, lost rejection evidence,
  unclosed resources, and tests that depend on POSIX deleting open database files.

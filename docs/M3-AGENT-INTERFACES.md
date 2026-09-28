# M3 typed agent interfaces

Authorized September 28, 2026 HST. Starting checkpoint: `5688d7f`.
Branch: `codex/m3-agent-interfaces`. Design/review: Astra Medium; scoped
implementation: Sol. M2's empirical limitations remain in force.

## Approved scope

Implement TechnicalAgent, OrderFlowAgent, RegimeAgent and
ContinuationStrategyAgent as deterministic Python interfaces around shared
calculations. They are local software components, not LLM calls or autonomous
broker processes. Preserve existing Market, Engine, strategy, risk, order,
provider, database and dashboard behavior. M4 arbitration and M5 execution
integration are outside this phase.

The interfaces are opt-in observation/candidate boundaries. Existing production
call paths remain authoritative and are not rerouted through new readiness gates.
No new dependency, background thread, broker connection or LLM service is needed.

## Contracts and ownership

- Frozen, deeply immutable evaluation context, feature observations, market
  frame and candidate records. Carry provider/contract/connection/epoch identity,
  local receipt watermark, event/receive/evaluation/expiry times, input basis,
  schema/calculation/code versions and a deterministic configuration digest.
- A context describes one source identity. Depth and trades from different
  sockets must be evaluated separately; M3 does not invent cross-stream joins
  or equate local receipt numbers with provider sequences.
- Capture a market frame under the existing owner's serialization/lock. Verify
  its last print matches the supplied event and its configuration digest matches
  the context. Freeze copied feature/readiness and legacy signal results before
  releasing ownership. Agents evaluate immutable frames without touching Market.
- Reject malformed identities, invalid schema/units, non-finite numbers and
  future observations. Expired outputs are explicitly stale, never fresh because
  a consumer rereads them. Missing feature values remain absent, not zero.
- Structured reasons describe known conditions. Do not invent an internal
  strategy rejection reason when the existing signal function returns None.
- Stable observation/candidate IDs bind input identity, values, policy/config/code
  versions and evaluation context. Same replay input yields the same output;
  different identity/configuration must not collide. No wall-clock/random IDs.
- Candidate records are distinct from orders and fills. Their strategy score
  remains a heuristic, not a calibrated probability. They confer no execution
  permission, account authorization or risk approval.

## Agent behavior

**TechnicalAgent** exposes existing feature values with units and the shared M1
readiness/basis. Reuse Market properties/profile results and the existing EMA
function; do not create alternate ATR, VWAP, EMA or profile formulas. Preserve
historical candle approximation labels and distinguish current VWAP from the
sample used by a completed-bar decision. No forming-bar data is substituted for
closed-bar strategy inputs.

**OrderFlowAgent** wraps the already implemented M2 book/trade-flow results.
Validate identity, watermarks and freshness at the boundary and preserve all
original metric provenance and empirical policy labels. Empirical eligibility
does not imply provider verification or permission to trade. No additional book
reconstruction or flow calculations occur here.

**RegimeAgent** exposes existing context such as ATR and VWAP basis/anchor.
There is no approved standalone regime classifier in the current code. Return
explicitly unavailable classification with a structured reason, instead of
inventing trend/range thresholds or a trained model in this interface phase.

**ContinuationStrategyAgent** wraps the frozen result of `Market.signal` without
reimplementing its conditions or arithmetic. Preserve every Signal field and
candidate attribution. Test positive long/short candidates and no-signal cases.
Feature readiness remains diagnostic; it must not silently change the legacy
strategy. Stale/future/mismatched observations are not usable new agent outputs.
Scalp behavior and existing `Market.signals` ordering remain unchanged.
Here, continuation family means all existing `Market.signal` outputs: VWAP
continuation, Profile continuation and Footprint rejection. The last name still
uses its existing classified bar data; M2 empirical depth is not substituted.

## Acceptance evidence

- Positive/nonempty candidate parity with existing continuation calculations;
  no-signal parity and unchanged source state.
- Deep immutability, deterministic serialization/IDs and copied nested data.
- Explicit units, versions, validity times, local sequence semantics and reasons.
- Rejection of mixed source identity, future observations, invalid values and
  mismatched configuration; stale outputs cannot be made ready by rereading.
- Empirical depth assumptions survive the agent boundary, unavailable flow never
  becomes zero, and separate source epochs cannot be silently combined.
- Replaying the same event sequence through shared Market/frame/agent boundaries
  yields identical observations and candidates. Preserve existing engine/replay
  golden decisions, fills and rejections; no authenticated tests are required.
- Full offline suite and Windows/macOS CI, exact changed-file list, updated
  handoff/roadmap, separate commits and feature-branch push. Stop before M4.

Implementation and exact-commit CI evidence are recorded below.

## Pre-implementation characterization

The unchanged `demo_prints()` sequence, applied to `Market(Config())` and
evaluated with `Market.signal` only when a bar closes, produces 1,347 closed
bars and 140 candidates: 70 long / 70 short, comprising 135 Footprint rejection
and 5 Profile continuation signals. Canonical JSON of the complete `asdict`
signal records has SHA-256:
`028dc43b878d6d949ab27a3b90b7dccf1c301b65991304bbbc37bead8c474f20`.
This deterministic synthetic characterization is a preservation test, not
market evidence, strategy validation or a training dataset.

## Integration contract

M3 introduces reusable interfaces without changing the application's dispatcher.
Market frames should be captured at the existing completed-bar scan boundary,
after the owner has applied the event, while holding that owner's lock. Do not
apply the event again to obtain an agent observation. Pass the real receipt
identity, explicit input basis and running build/configuration versions.
Before the first identified event, do not fabricate a receipt just to invoke an
agent; the owner continues to report missing market data.

`capture_market_frame(market, event, context)` copies one coherent input.
`TechnicalAgent.evaluate(frame)`, `RegimeAgent.evaluate(frame)` and
`ContinuationStrategyAgent.evaluate(frame)` are deterministic consumers.
Their optional `as_of` reevaluates the immutable input at a later time without
renewing its original expiry. The caller must use the validity information;
an old stored result does not update itself as wall time passes.
Technical/regime aggregate readiness means some context is available, not that
every field is ready. Consumers must inspect each requested feature's status
and basis. In particular, an available ATR does not make the unavailable regime
classification valid.

`OrderFlowAgent.evaluate(context, source)` accepts one identified M2 source.
Trade and depth connections may differ; evaluate them with separate source
contexts. Empirical depth requires the full `EmpiricalDepthView`, not just its
numeric book metrics, because its per-side freshness/evidence is necessary.
The source payload remains immutable provenance; normalized feature values are
the consumer-facing availability boundary. Archived source payloads may retain
old numbers after the new observation is marked stale; they are not fresh values.

No wrapper recomputes or extends M2 freshness. At the empirical side-age cutoff,
new best-price notifications cannot refresh an old bid or ask. No feature or
candidate record approves execution. M4 must separately define any observation
combination, and M5 any execution authorization; neither is started here.


## Phase result — September 28, 2026 HST

**M3 COMPLETE within its approved interface scope.** Local full offline suite:
481 passed, 0 failed, 0 errored, 0 skipped in 23.696 seconds (Windows,
Python 3.12.10). Seventeen tests were added; baseline was 464. All four Windows/macOS Python 3.11/3.12 CI jobs pass the same 481 tests;
see the publication checkpoint below.

| Acceptance area | Evidence |
| --- | --- |
| Shared calculations / legacy parity | 1,347 completed-bar frames; 140 candidates, all fields and canonical hash identical to the pre-implementation characterization; 1,207 no-signal frames. |
| Immutable typed boundary | Nested defensive copying, finite numeric/schema checks, config binding, attribution, deterministic serialization/IDs and immutable reasons tested. |
| Availability / provenance | Per-feature readiness, distinct prior-day/week coverage, explicit OHLC approximation, stale/future/mixed-source rejection and non-renewable expiry tested. |
| M2 integration | Strict book, real trade accumulator including unknown sides/receipt gap, and full empirical evidence wrapper tested. Empirical-only metrics cannot bypass evidence checks. |
| Real capture reuse | Both preserved captures replayed read-only into the new OrderFlowAgent; five empirical features available at each final observation, all unavailable at the original side-age cutoff. Labels remain unverified and unauthorized for trading. |
| Trading preservation | Existing production Python, UI, provider, strategy, risk, execution and storage files unchanged. Existing full offline regression suite passes. |

Real capture checks used 8,987 initial observations and 7,755 recovery
observations. SHA-256 before/after remained respectively:
`88fa8f3a3004d4ab31c08a1b05b0624bac3fc7ce773fddad1334f5136c2dc317`
and `a111e80261dddcf5d380083ca1c209ad12434289f22c3bc66cd1057ed650218f`.
Their existing paths are `MNQ-Pilot/reports/depth-api-20260922T115953Z-ce639a53.jsonl`
and `MNQ-Pilot/reports/depth-recovery-20260924T005414Z-c4944c42-second.jsonl`.
Captures remain local and ignored. No new provider session, runtime database
change, backup modification, dependency or live trading behavior was introduced.

### Exact changed files

- `AGENTS.md`: records M3 authorization and phase stop.
- `MNQ-Pilot/pilot/agent_contracts.py`: immutable context/frame/observation/candidate contracts.
- `MNQ-Pilot/pilot/agent_interfaces.py`: four deterministic wrappers and coherent frame capture.
- `MNQ-Pilot/tests/test_agent_contracts.py`: contract and defensive-copy validation.
- `MNQ-Pilot/tests/test_agent_interfaces.py`: shared-feature, legacy parity and M2 boundary regression tests.
- `docs/M3-AGENT-INTERFACES.md`: design, integration contract and phase evidence.
- `docs/CURRENT_ARCHITECTURE.md`: implemented boundary and unchanged dispatcher.
- `docs/MIGRATION_ROADMAP.md`: M3 completion and M4 next-phase boundary.
- `docs/SESSION-HANDOFF.md`: current state, verification and next-phase precautions.

### Remaining limits and next phase

M3 adds interfaces; the running application is not rerouted through agents.
The owner must serialize capture after applying an identified event at its
completed-bar scan boundary. Aggregate READY means some context is available;
consumers must inspect individual feature status and expiry. Historical OHLC
approximations remain approximations. No approved regime classifier exists,
so classification remains unavailable. Legacy strategy scores are not probabilities.
M2 empirical eligibility does not establish complete depth or exchange continuity.
Authenticated macOS and new live integration are not tested by this phase.

Next is M4 deterministic combination/arbitration with explicit priority,
conflicts, correlated inputs, stale/missing rejection, stable ties and no-trade
reasons. Astra Medium is recommended because these decisions cross feature,
strategy and state-validity boundaries. M4 requires approval and is not started.


## Publication checkpoint — September 28, 2026, 01:13 HST

Implementation commit `43f3784138735894de638681e2a0b6a5b5381164` is pushed to
`origin/codex/m3-agent-interfaces` in the verified private repository.
[CI run 36414166787](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36414166787)
passes all four Windows/macOS Python 3.11/3.12 jobs on that exact commit:
**481 passed / 0 failed / 0 errored / 0 skipped in each job**.
Local and remote were synchronized and the tree was clean after the code push;
this documentation-only checkpoint records that evidence. No merge, force push,
strategy/risk/order change or runtime artifact publication occurred. The staged
history/index scan found zero forbidden paths, tracked ignored files or secret
pattern candidates (pattern scanning is not a proof against all possible secrets).
M3 is complete; stop before M4.

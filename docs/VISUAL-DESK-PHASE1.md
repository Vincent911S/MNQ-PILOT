# Visual Trading Desk Phase 1 - shared observational runtime

Implementation report, October 2, 2026 HST. Branch:
`codex/visual-desk-phase1`, based on `85ad8c1`.
Authorization: [approved phases 1-3](VISUAL-TRADING-DESK-PLAN.md).
Phase 1 is complete within its observational scope; publication/CI evidence is below.

## Implemented boundary

`pilot.visual_runtime` composes the existing TechnicalAgent, RegimeAgent,
ContinuationStrategyAgent and deterministic M4 DecisionEngine. It does not
introduce a new strategy, classifier, risk policy or execution authority.
`evaluate_market_frame` uses explicit evaluation times and frozen M3 inputs;
identical inputs/time/configuration/code yield identical observations/decisions.
An optional OrderFlowAgent input requires an explicit typed source/context pin.
The App does not connect a live depth source in this phase: absence is unavailable,
not a zero-valued metric. Empirical M2 evidence retains its restrictions.

App captures at completed-bar transitions under its existing serialization,
after the unchanged Engine consumes the print. It enqueues immutable frames to
one bounded observational worker. Evaluation and journal IO are off the market
lock. The worker has no mutable Market/App, account or broker reference. Only
the `visual_desk` snapshot field is added; GUI work belongs to phase 2.

The scope is explicitly `continuation_shadow_only`, independent of whether the
current paper UI selects scalp, mixed or continuation rules. A selected shadow
candidate is not an order, account approval or mirror of the complete paper path.
Risk/strategy/order rules and legacy adaptive paper behavior are unchanged.

## Identity, evidence and lifecycle

Records retain frame/task/decision identifiers, chart bar anchor, provider,
contract/connection/epoch, receipt watermark, event/receipt/evaluation/expiry
times, configuration digest and source/calculation/schema versions. The code
fingerprint normalizes newlines for platform consistency. Operational record
times and queue scheduling remain distinct from deterministic logical evaluation.

Real TradeEvent identity passes through the live receive/apply boundary.
Synthetic demo events are explicitly labeled synthetic. Historical bootstrap
plain Prints lack receipt identity and are skipped with a missing-provenance
record; the newest receipt is never reassigned to an earlier buffered print.
This phase does not reconstruct missing historical provenance.

The separate worker-owned journal uses exclusive new JSONL files under ignored
`MNQ-Pilot/data/visual-desk/`, with a per-run byte budget and a sequence/hash chain.
Outputs are persisted before publication. Earlier journals are never overwritten
or migrated. Verification detects changed records, broken chains and partial
final lines; the unkeyed chain is an integrity check, not proof against deliberate
rewriting of an entire file or deletion of complete trailing records.

Queue overload records explicit loss summaries/counters. Storage failure halts
observer publication and leaves a visible sanitized error. If storage itself is
unavailable, no claim of durably saved failure evidence is made. Exceptions do not
include arbitrary provider/library message text. Source/epoch/reset invalidation
prevents late old-generation results from becoming current. Shutdown rejects
new work and has a bounded wait; an unresponsive worker's journal must not be
closed underneath it. Existing runtime databases/backups remain untouched.

Snapshots retain recorded decision IDs and compute freshness without reevaluating
agents or renewing validity. Times before the recorded evaluation/receipt return
not-yet-available and no currently usable candidate. Archival attribution remains
explicitly separate from current usability. A no-candidate observation is distinct from stale
input. Capture is once per completed bar, so an old frame can expire between bar
closures even while the underlying tick feed is healthy. Its stale status is not
by itself a provider failure. Synthetic replay frames require their logical time
when inspected historically; wall-clock inspection must not pretend they are live.

## Verification

Before implementation, the unchanged 637-test offline suite passed on Windows
Python 3.12.10, zero failed/errored/skipped. The restricted sandbox run encountered
temporary-directory AccessDenied errors; the credential-free runner outside that
sandbox passed. No cleanup suppression was introduced to accommodate the sandbox.

Final local Windows Python 3.12.10 suite: **649 passed / 0 failed / 0 errored /
0 skipped** (50.501 seconds), including 12 new runtime/integration tests.
`git diff --check` passes. Implementation commit
`ee816ffd89cac6351e945fe39455aed43170b8bf` is published to
`origin/codex/visual-desk-phase1` in the verified private repository; remote SHA
matches and upstream tracking is configured. No merge or history rewrite occurred.
Exact-commit [Windows/macOS CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/37086818287)
passed all four jobs: Windows/macOS with Python 3.11.9/3.12.10, **649 passed in each,
zero failed/errored/skipped**. Job logs were checked for their test summaries.
macOS offline compatibility is CI-tested; authenticated provider/macOS and
integrated live-session latency are not certified. A docs-only checkpoint records
this evidence after the implementation commit. No runtime artifact was staged.

The full 1,347-frame synthetic replay preserves all 140 continuation-family
candidates and their characterized signal hash:
`028dc43b878d6d949ab27a3b90b7dccf1c301b65991304bbbc37bead8c474f20`.
Tests also exercise exact identity and source invalidation, no-candidate/stale/
not-yet-available states, paper-state parity, historical provenance skips,
capture/telemetry failure isolation, queue overflow, journal limit/integrity,
bounded shutdown and launcher cleanup. This is offline evidence, not active-session
latency or broker certification.

## Files changed

- `MNQ-Pilot/pilot/visual_runtime.py`: new pure evaluation, worker and activity journal.
- `MNQ-Pilot/pilot/server.py`: completed-bar observation hooks and additive snapshot.
- `MNQ-Pilot/pilot/market_data.py`: explicit synthetic provider identity for demo data.
- `MNQ-Pilot/tests/test_visual_runtime.py`: runtime/integration regression coverage.
- `AGENTS.md`: approved phase scope and News and Market Context Agent requirement.
- `docs/VISUAL-TRADING-DESK-PLAN.md`: approved phases 1-3 and proposed phases 4-6.
- `docs/VISUAL-DESK-PHASE1.md`: implementation/acceptance report.
- `docs/CURRENT_ARCHITECTURE.md`, `docs/MIGRATION_ROADMAP.md`,
  `docs/SESSION-HANDOFF.md`: current implementation status and phase handoff.

## Limits and next phase

No UI redesign, news subscription, LLM connection, paid external call, broker
operation or new authenticated live validation occurred. Practice certification
remains pending after the signed-stop correction. No news-driven trade gate,
automatic production promotion or funded/live activation is authorized here.

Phase 2 (already approved) will expose the actual activity record through chart
markers, agent inspectors, supervisor status and replay navigation. Phase 3
(already approved) adds supervised AI research and the requested News and Market
Context Agent with bounded polling, evidence links, sector/equity judgments and
time-of-availability controls. Phases 4-6 remain proposed. Stop at this phase
boundary and report the evidence before continuing.

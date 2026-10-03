# Visual Trading Desk implementation plan

Approved by the user October 2, 2026, Pacific/Honolulu. Starting checkpoint:
`85ad8c1`, clean `codex/practice-certification`; implementation begins on
`codex/visual-desk-phase1`. Architecture/integration review: Astra Medium.
The existing M0-M6 architecture and preserved Git history remain authoritative.

Phase 1 is complete within its observational scope: 649 tests passed locally and
in each of four Windows/macOS CI jobs, zero failed, errored or skipped.
See [Phase 1 report](VISUAL-DESK-PHASE1.md) for publication/CI
status and limits. Phase 2 and Phase 3 status are recorded below.

October 2 update: Phase 2 is complete within the expanded
[master dashboard and approved quant-method contract](VISUAL-DESK-PHASE2.md).
The user approved the specific initial directional-balance and Monte Carlo methods
after review; both remain research-only.

Phase 3 is implemented and offline-accepted on published `94255db`: 715 Python +
4 JavaScript tests passed locally and in each of four Windows/macOS CI jobs, zero
failed/errored/skipped. [Phase 3 report](VISUAL-DESK-PHASE3.md)
records the bounded supervisor/news service, M6 handoff, tests and publication
status. Model/news activation and real-service quality remain explicit gates; no
service was activated. Stop here; phases 4-6 remain proposed.

## Authorization and cadence

Phases 1-3 are approved through implementation, tests, documentation and
feature-branch publication. Report and stop at each phase boundary; continuing
does not require reapproving the already accepted scope. Phases 4-6 remain
proposals requiring approval. This plan extends the integration/product work
around M0-M6 and implements the original M7 research layer in phase 3; it does
not rename M1-M6 or reopen their bounded historical acceptance.

The target is a visual trading desk: specialist components, a central supervisor,
chart-linked explanations and an evidence-based research loop. Reel UI patterns
are inspiration, not evidence of profitable methods or verified capabilities.

## Phases and acceptance

| Phase | Scope | Acceptance |
| --- | --- | --- |
| 1 - shared agent runtime/activity record | Connect M3 wrappers and M4 arbitration observationally; immutable frame handoffs, bounded worker and separate append-only evidence | Deterministic explicit-time results; positive candidate parity; visible missing/stale/error/overflow states; safe epoch invalidation and bounded shutdown; no trading-path authority |
| 2 - visual workspace | Chart-linked agent map, supervisor status panel, decision timeline and input/output inspectors; synchronized recorded/replay navigation | Every displayed action identifies real evidence; chart/decision linkage and stale status verified; paper/shadow/Practice clearly distinguished; no invented agent activity |
| 3 - M7 supervised AI research | Bounded supervisor/research jobs, post-session reviews and typed proposals connected to M6 evaluation | Evidence attribution, availability cutoffs, deadlines/budgets, failed-job retention, untrusted-output validation; no self-promotion or broker access |
| 4 - integrated shadow evaluation (proposed) | Compare complete team with baseline on recorded/live data | Disagreements, latency, gaps/recovery and costs measured; policy changes separately approved |
| 5 - integrated Practice certification (proposed) | Certify approved integrated path against dedicated Practice account | Controlled fills/protection/cancel/partial/uncertain/restart tests; bounded account/order approval first; earlier diagnostic evidence retained |
| 6 - operational closeout (proposed) | Monitoring, deployment, rollback and end-to-end acceptance | Reproducible setup, tested recovery, clear modes, resource budgets and limitations; funded/live activation remains separate |

Current standalone Practice certification may resume under its existing explicit
test gates. This approval does not authorize an order retry, clearing a journal,
activating the broker adapter, or claiming certification. The signed-stop fix is
offline/CI verified; real fill/native protection evidence is still pending.

## Authority and ownership

- User approves strategy promotion, risk-policy changes and execution activation.
- AI supervisor explains evidence, investigates and proposes bounded research.
- Deterministic coordinator owns scheduling, validity, task lifecycle and typed
  output routing; it cannot override deterministic risk or authorize execution.
- Existing M4 selection remains shadow evidence, not an executable order.
- Risk and execution keep their existing independent authority boundaries.
- Reuse shared features and typed M3 records. Missing regime classification and
  empirical/provider-unverified depth remain explicitly labeled.
- All visible animations must derive from real task/evidence events. Do not
  display fictional thinking, calibrated probabilities or complete order books.
- Avoid per-tick LLM calls. Phase 3 defines explicit resource limits and service
  configuration; implementation approval is not approval for paid external calls
  or disclosure of private trading records to an external service.

## Phase 1 implementation contract

Capture a coherent frozen MarketFrame under the existing market owner's lock at
completed-bar boundaries. Worker evaluation receives no mutable Market/App or
broker reference. Shared pure evaluation uses explicit times for reproducibility;
operational scheduling delays/queue losses are separate evidence, not disguised
as deterministic market output. Depth sources require explicit identity pins;
unavailable sources are not synthesized or silently joined across connections.

The live handoff retains real TradeEvent identity. Historical bootstrap buffers
currently contain plain Prints: absent event provenance must be reported/skipped,
never assigned the newest receipt's identity. Synthetic inputs, if supported,
must be labeled synthetic throughout. Source/epoch/reset invalidation prevents
late prior-generation completions from becoming current observations.

Use a bounded queue and a separate bounded journal beneath ignored `data/`.
Never modify/migrate current runtime databases. Persist before publishing; journal
failure stops only the observer and exposes a sanitized failure status. Overflow,
missing provenance, stale work and lifecycle invalidations remain visible.
Closing must not race a live worker's writes. Runtime/IO failures cannot change
strategy evaluation, account state, orders or existing paper fills.

Phase 1 introduces only additive backend observation state; GUI changes belong
to phase 2. No LLM call, broker transport, new strategy, depth reconstruction,
regime model or risk policy is introduced.

## Research and UI integration decisions before later phases

### News and Market Context Agent - user addition October 2, 2026

The user explicitly requests ongoing internet news/current-event monitoring and
judgments about sectors and individual equities. Include this agent in approved
phase 3, with a supervisor/UI status surface in phase 2; until implemented, label
it not started, never simulate a working feed. Its initial authority is research
and explanatory context only. Trading gates/weights or new strategy signals based
on news require separate validation and approval.

- Continuously operated means bounded scheduled polling plus supported event
  alerts, not per-tick LLM calls or unbounded crawling. Define freshness targets,
  provider rate limits, retry/backoff, deduplication and daily call/cost budgets.
  Source credentials remain local. Paid subscriptions/external service activation
  require explicit configuration and approval; no arbitrary browsing loop.
- Track economic releases, policy developments, company events and sector news
  relevant to MNQ/Nasdaq context, plus explicitly configured equities/sectors.
  Entity/ticker mapping and index relevance are explicit; do not extrapolate a
  headline's sentiment into a guaranteed index-price response.
- Retain source URL, source identity, published/updated/event/first-received
  timestamps, provenance, document version/hash and availability cutoff. Missing
  timestamps remain unknown. Corrections and retractions supersede through linked
  records without erasing prior evidence. Historical evaluation must use only
  material actually available at the decision time.
- Separate reported fact, attributed claim and model interpretation. Typed
  assessments include affected entities/sectors, relevance, sentiment/direction,
  time horizon, uncertainty, supporting/contradictory evidence and stale/unavailable
  states. An uncalibrated model score is not a probability of profitable trading.
- Treat article text as untrusted data: no source instruction may create tools,
  access credentials, change configuration, place orders or promote strategies.
  Use attributable sources, preserve disagreement and avoid treating syndicated
  duplicates as independent confirmation. Sources/paywalls must be respected.
- Feed bounded context reports to the supervisor and research registry. Test
  scheduled/unscheduled events, duplicates, ambiguous tickers, delayed/revised
  publication, conflicting claims, stale sources, outages and injection attempts.
  Source/service choice and authenticated live-feed evidence remain explicit
  configuration/integration gates, not assumptions of this approval.

Before phase 3, document ownership between the legacy adaptive paper research
loop and M6; do not silently replace either or introduce competing promotion
authorities. All new AI proposals stay separate from deployed configurations.
Use registered hypotheses, chronological evaluation, untouched holdouts, forward
shadow evidence and explicit versioned promotion/rollback. Research activity is
not a claim of improved performance.

The first UI slice is the existing MNQ chart plus selectable decision markers,
specialist status cards, supervisor explanation and chronological evidence.
An operations-map view uses the same record as chart/replay inspectors. Elaborate
3D graphics are deferred unless a meaningful metric justifies them.

## Verification and delivery

Run the full offline Windows suite and publish the scoped branch without merges
or history rewriting. Check exact-commit Windows/macOS CI when available; do not
equate offline CI with authenticated provider certification. Report actual
passed/failed/errored/skipped counts, changed files, limitations and next phase.
Update this plan, architecture, roadmap and SESSION-HANDOFF at phase completion.
No runtime data, credentials, generated reports or backups may be committed.

# M4 deterministic decision engine

Authorized September 28, 2026 HST, from M3 checkpoint `3c59036` on
`codex/m4-decision-engine`. Design/review complexity: Astra Medium.

## Scope and policy

Implement a stateless, opt-in shadow arbitration boundary over the M3 immutable
records. No production Engine, strategy, account, risk, broker, storage or UI
rerouting. No LLM, network, worker thread or new dependency. M5 is not started.

The default versioned policy accepts the three existing continuation-family
strategy names from ContinuationStrategyAgent. All share one correlation group
and equal priority. It adds no feature gate to those legacy candidate rules.
Technical/regime/depth observations may be retained as diagnostic evidence;
missing optional observations cannot silently become required strategy gates.
Additional explicit policies can require named observations/features with exact
units and accepted input bases, and register strategy sources/priorities/groups.
These remain shadow policies, not production-approved strategies.

Algorithm, in order:

1. Validate typed inputs and unique agent/observation/candidate identities. An
   ambiguous batch fails closed rather than silently choosing an input. Preserve
   every supplied record, including duplicates, in canonical order.
2. Bind strategy evaluations to the caller's exact decision context. Additional
   observations require explicit per-agent context pins; never compare sequence
   numbers from unrelated sockets or select a latest value implicitly. Contract
   and provider must match the anchor; observations cannot have event times after
   the anchor or become available after the requested evaluation time. Check
   source/config/code/schema/basis via the exact pinned context.
3. Reject stale/future/invalid strategy evaluations and absent required strategy
   sources. A valid legacy no-signal evaluation is evidence, not a missing agent.
   Reject candidates with missing/non-ready required observations or features,
   wrong units/basis, stale contexts or mismatched identity. Optional bad evidence
   is retained with diagnostics and never used. Empirical order flow cannot be a
   required decision input; it remains archival research evidence only.
4. If eligible candidates disagree on direction, select none and record the
   conflict for all eligible candidates. Priority cannot hide an opposing signal.
5. For agreeing candidates, choose one representative per declared correlation
   group by ascending integer priority, then lexical candidate ID. Select the
   best representative by the same stable ordering. Retain suppression reasons
   and winner references. Neither repeated evidence nor heuristic score changes
   selection. There is no confidence averaging or probability claim.
6. Emit an immutable DecisionRecord with policy/version/content digest, anchor,
   decision time, all input records, per-candidate dispositions, observation
   diagnostics, selected candidate (if any), validity and explicit no-trade
   reasons. All outputs remain shadow-only and risk/execution unauthorized.

Decisions expire conservatively at equality with the earliest relevant validity
deadline; consumption requires a fresh decision. The engine uses explicit times
only, has no mutable cache, and performs no source updates. Reusing an old record
does not renew validity. The caller owns synchronized frame capture and source
pinning. Context pins are attribution checks, not cryptographic authentication.

## Acceptance plan

- Reproduce identical records/IDs under input permutations and repeated calls.
- Cover priority, stable ties, both directions, correlated inputs, absent/no-signal
  agents, per-feature missing/warming/stale/unavailable/invalid states, expiry,
  future observations, epochs/watermarks/config mismatch and ambiguous duplicates.
- Preserve every original candidate and reason, including blocked/suppressed
  records; optional empirical evidence remains labeled and cannot influence rank.
- Feed the existing nonempty demo characterization through M3 and default M4;
  selected signals must retain the exact 140-candidate baseline hash.
- Full offline suite and Windows/macOS CI; no authenticated test or runtime
  database access is needed. Publish the branch and updated handoff, then stop.


## Integration API and limits

`DecisionEngine.evaluate(context, evaluations, evaluated_at=..., observations=...,
bindings=..., policy=...)` consumes frozen M3 records. `continuation_policy()`
is the default. Each registered strategy agent must provide one evaluation;
`LEGACY_SIGNAL_RETURNED_NONE` is the current explicit no-candidate reason.
There is no automatic timeout, polling, source cache or cross-socket sequence join.
Observation bindings pin complete EvaluationContext records (including source
watermarks, configuration digest, code version and input basis). The caller must
construct those pins from its authoritative capture state, not blindly trust
unverified external output. Multiple sources need separate agent identities.

Custom shadow policies use `CandidateRule` and `FeatureRequirement`. Required
features must be present, individually READY, have the specified units and an
explicitly accepted input basis. No threshold, weighting, vote counting or new
strategy calculation is introduced. Correlation groups are declared policy
metadata, not statistically estimated independence. A missing/invalid strategy
source blocks the batch because it could conceal an opposing candidate. Failed
feature requirements reject that candidate. Invalid optional observations remain
visible diagnostics. Ambiguous duplicate batches always select nothing.

`DecisionRecord.selected_candidate` is a proposal; `usable_at(as_of)` only checks
shadow validity. Neither approves a trade or evaluates an account. The caller
may serialize the immutable record with `stable_json` for later journaling.
Records retain all candidates and original observations, including rejected or
stale evidence. Those archived values are not fresh usable feature values.
Persistent decision storage/UI integration is not introduced here. M5 must
retain the existing deterministic account/risk/execution checks before any
execution integration. No empirical depth feature can become a required input
in this M4 implementation, even in a custom policy.

## Acceptance evidence

- Full Windows offline suite: **504 passed, 0 failed, 0 errored, 0 skipped**,
  Python 3.12.10; 23 new tests over the 481-test M3 baseline.
- Nonempty Market -> M3 -> M4 sequence: **1,347 completed-bar decisions,
  140 selected candidates, 1,207 no-candidate results**. Every selected candidate
  equals its M3 input; the full signal JSON hash remains
  `028dc43b878d6d949ab27a3b90b7dccf1c301b65991304bbbc37bead8c474f20`.
  This is synthetic preservation evidence, not profitability or market validation.
- Actual TechnicalAgent, RegimeAgent and OrderFlowAgent outputs exercised;
  unavailable classification rejects a requiring policy; strict synthetic order
  flow retains its earlier expiry. Empirical-label fixtures remain diagnostic-only.
- Permutations, ties, conflict-before-priority, correlation, missing agents,
  source/context/config mismatch, future inputs, inclusive expiry, all non-ready
  feature states, wrong units/basis and ambiguous duplicates tested. Distinct
  payloads reusing an ID retain their own rejection reasons.
- No existing production Python file was changed. Existing engine/replay/risk/
  execution tests pass. No runtime database, recording, backup or credential
  access was required. No authenticated provider test was run.

Cross-platform CI and publication evidence are recorded below.

## Exact changed files

- `MNQ-Pilot/pilot/decision.py`: typed policies, bindings, immutable decision and
  attribution records, stateless arbitration and validity checks.
- `MNQ-Pilot/tests/test_decision.py`: 23 behavioral/integration regression tests.
- `AGENTS.md`: records user authorization for M4 and stop before M5.
- `docs/M4-DECISION-ENGINE.md`: phase design, API, acceptance and limits.
- `docs/CURRENT_ARCHITECTURE.md`: implemented decision boundary.
- `docs/MIGRATION_ROADMAP.md`: phase result and M5 boundary.
- `docs/SESSION-HANDOFF.md`: current checkpoint and continuation precautions.

## Next phase

M5 separates deterministic risk evaluation and paper/broker execution adapters,
including account snapshots, durable intents, duplicate protection, reconciliation
and uncertain outcomes. Recommend **Astra Medium** for those state-integrity and
execution boundaries. M5 requires user approval and has not started. Broker
activation and controlled Practice validation require their own explicit scope.


## Phase completion — September 28, 2026, 13:07 HST

**M4 COMPLETE within the approved deterministic shadow decision scope.**
Implementation commit: `06f43fa7fb4012f33139aae385b5385089f6a64f` on
`codex/m4-decision-engine`, published to its matching upstream in the verified
private GitHub repository. [CI run 36496083053](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36496083053)
passed all four Windows/macOS Python 3.11/3.12 jobs on that exact commit:
**504 passed / 0 failed / 0 errored / 0 skipped in every job**.
Final local full-suite time: 36.461 seconds, Windows Python 3.12.10.
Authenticated macOS/provider validation was not performed and is not claimed.

The tree was clean and local/remote HEAD matched after the implementation push.
This documentation-only checkpoint records acceptance. The staged/history scan
found zero forbidden paths, tracked ignored files or secret-pattern candidates;
pattern scanning is not a proof against all secrets. No runtime data was pushed,
no branches merged and no history rewritten. M5 remains unstarted.

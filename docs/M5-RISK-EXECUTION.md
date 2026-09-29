# M5 risk and execution boundaries

Authorized September 28, 2026, based on synchronized checkpoint `373b08a`.
Branch `codex/m5-risk-execution`. Astra Medium design/review; Sol performs the
bounded mechanical shared-risk/paper extraction under that design.

## Approved phase implementation

- Extract the existing risk planner and paper entry-block checks into shared
  deterministic functions. Preserve arithmetic, reason precedence, special
  paper/research modes and compatibility imports. No new sizing/strategy rules.
- Extract existing paper fill/exit/protection methods into a paper execution
  owner used by Engine, preserving hooks, order, fees, stops and fill semantics.
- Add immutable account snapshots and an opt-in shadow RiskDecision over M4.
  Require matching configuration and fresh decision/account evidence. This
  computes a plan but grants no broker authorization. Research budgets cannot
  enter a Practice/account execution path.
- Add a separate explicit Practice intent adapter, disabled by default and not
  connected to the launcher, dashboard, M4 or automatic recovery. It uses the
  existing ProjectX verification/native-bracket transport, preserving local
  enable/account guards. No credentials or broker session are used in tests.
- Persist immutable basket/leg intent before a send, claim once transactionally,
  record uncertain outcomes without retry, retain acknowledged-but-unconfirmed
  orders, and reconcile with explicit complete typed readback evidence. Partial
  baskets and unknown outcomes retain the account reservation. Reconciliation
  performs no cancel, close or stop modification; native protection is untouched.
- New dedicated SQLite intent stores only: refuse unrelated databases/unknown
  schema and perform no migration of existing journals. Backups/runtime data
  remain unchanged. Any future schema migration requires verified backup first.

Existing PracticeSession remains its own guarded experimental runner; its live
activation/certification and integration with the new intent adapter require a
separate scope. The durable adapter is infrastructure, not a newly enabled bot.
Normalized broker evidence is a trusted adapter boundary, not proof supplied by
an LLM or a claim of exchange exactly-once delivery. Lost replies remain unknown
until positive readback matches identity, tags and quantities. Absence alone
does not establish rejection/cancellation. Fail closed after restart; never replay
an outstanding send. Positive terminal-order and flat-account evidence is needed before
another intent can reserve the same account. Completed decision identities cannot
be reused to submit a duplicate basket.

## Acceptance plan

Preserve existing risk and replay goldens, exercise account/config/freshness and
research separation, test intent durability/concurrent duplicate claims/restart,
partial baskets, lost replies, stale/incomplete/contradictory reconciliation,
and retention of native protection with fake transports. Run the full offline
suite and Windows/macOS CI. Publish evidence/handoff then stop before M6.
Offline results do not certify actual broker fills, native brackets or races.


## Implemented boundaries

`pilot.risk` owns the original `plan_trade_checked` calculation and shared
`entry_block` precedence. `pilot.domain` preserves compatibility entry points.
Engine captures an immutable AccountSnapshot for its shared entry gate and
inherits `PaperExecutionMixin`, which owns the original five fill/position methods.
No arithmetic, stop, sizing, target, fee or fill rule was changed. PracticeSession
also retains its existing planner semantics through the domain compatibility path.

`evaluate_shadow_risk` accepts M4 DecisionRecord, Config, AccountSnapshot and an
explicit evaluation time. It validates config/digests, record usability, account
freshness bounded by stale_seconds, source quality rejection and entry gates.
Independent-trial budgets require the actual all-session PaperConfig. Its frozen
ShadowRiskDecision carries decision/candidate/account snapshot IDs, config digest,
reasons, expiry and an immutable plan. Execution authorization is always false;
Practice snapshots are explicitly refused on this shadow path.

A separate `assess_practice_risk` accepts an existing frozen continuation signal
and a Practice-mode AccountSnapshot, exact account Config, contract/decision/code
identity and current time. It invokes the shared planner and entry gates without
research budget bypass. PracticeRiskApproval is a local risk result, not broker
permission. The new PracticeExecutionAdapter is disabled unless explicitly
constructed with enabled=True; even then it invokes existing verify_practice
(including the local enable flag), checks current balance and empty exposure,
rechecks configuration/risk/freshness before each leg, and uses original native
ProjectX.bracket payload construction. It accepts neither M4 DecisionRecord nor
ShadowRiskDecision as execution authorization. Existing launchers do not construct
this adapter and existing PracticeSession is not silently switched to it.

## Intent store and recovery contract

IntentStore uses a dedicated version-1 SQLite database with an application ID,
short-lived explicitly closed connections, FULL synchronous commits and atomic
write transactions. Existing unrelated/unknown-version/damaged databases are
refused without migration. No running application database was opened or changed.
All intent files are runtime data excluded by .gitignore. Any later schema change
must create and verify a separate consistent backup first.

An OrderIntent binds account, contract, decision/risk IDs, config digest, code
version, exact immutable plan and validity. Its identity binds the decision;
a different payload for that identity is refused. Preparation reserves the
account. A durable one-time claim precedes dispatch, and a per-leg dispatch event
precedes every send. A reply records only acknowledgement, never a fill. Missing,
duplicated or lost order IDs halt remaining legs and retain UNKNOWN. If even
writing UNKNOWN fails, DISPATCHING persists and still prohibits resend on restart.
No stored intent automatically transmits after restart.

ReconciliationEvidence must be explicitly complete, fresh, correctly scoped and
not older than the latest transition. Each attempted leg needs positive matching
tag/order/contract/side/quantity evidence; absent orders remain unresolved even
when a snapshot reports no exposure. Fills cannot regress. Partial/full fills
remain distinct from a closed account. Only terminal leg evidence plus zero
account exposure and zero open orders release the reservation. A never-sent
PREPARED intent may be explicitly abandoned locally; an attempted one cannot.
A completed decision ID remains non-reusable. Later exposure readback reopens the
reservation and blocks a prepared next claim. Reconciliation issues no broker
mutations; it never cancels native stops to make a ledger appear resolved.

These guarantees apply to all writers using **one authoritative intent-store
path per reserved account**. Separate stores/processes outside that ownership are
not coordinated. The future integration owner must supply truthful complete
normalized readback and current session floor/day P&L/counters; the code does not
infer them from an account balance. No provider-specific readback collector or
automatic account restart/cleanup is activated. REST snapshots are not claimed
to be atomic exchange state, and custom tags are not claimed to provide broker
exactly-once delivery. Controlled Practice certification and integration of this
adapter are separate follow-up work before any activation. Existing Practice
runner restrictions and its reconciliation behavior remain unchanged.

## Verification

Full local offline suite: **541 passed / 0 failed / 0 errored / 0 skipped**,
Windows Python 3.12.10. Added 37 tests (11 risk-boundary and 26 intent/adapter tests)
to the 504-test M4 baseline. All four Windows/macOS Python 3.11/3.12 CI jobs pass the same 541 tests;
see the publication checkpoint below.

| Acceptance area | Evidence |
| --- | --- |
| Risk/fill preservation | Independent AST comparison against `373b08a`: original plan_trade_checked and all five paper methods identical; long/short/scalp/rejection goldens and existing replay/engine tests pass. |
| Account/agent boundary | M3 -> M4 -> shadow risk integration; immutable plans, config/freshness/quality checks, capped expiry and research/Practice separation tested. |
| Durable ownership | Two independent SQLite connections contend for one claim; only one succeeds. Prepared intent persists before transmission; unrelated database hash unchanged after refusal. |
| Uncertain outcomes | Lost second reply, missing/duplicate order ID, expiry mid-basket, acknowledgement-persistence failure and failure to record UNKNOWN all prohibit resend. |
| Restart/reconciliation | Outstanding claims block resend/new account intent; incomplete/stale/future/wrong-identity/contract/side evidence refused, absent orders remain unresolved, fills cannot regress, complete terminal/flat evidence releases account only. |
| Protection | Fake transport only; no reconciliation cancel/close/stop mutations. Existing native-protection tests retained. |

No authenticated provider call, Practice launch, live/funded order, runtime-data
migration or backup change was performed. Synthetic/fake tests do not certify
actual fills, cancellation races, native protective brackets or provider readback.

## Exact changed files

- `AGENTS.md`: M5 authorization and phase boundary.
- `MNQ-Pilot/pilot/domain.py`: compatible shared-planner forwarding.
- `MNQ-Pilot/pilot/engine.py`: shared risk gate and paper execution ownership.
- `MNQ-Pilot/pilot/risk.py`: extracted planner, account snapshots and shadow risk.
- `MNQ-Pilot/pilot/paper_execution.py`: unchanged extracted paper fill lifecycle.
- `MNQ-Pilot/pilot/order_intents.py`: typed intent/readback records and durable store.
- `MNQ-Pilot/pilot/practice_execution.py`: disabled-by-default adapter and separate deterministic Practice risk approval.
- `MNQ-Pilot/tests/test_risk_boundary.py`: risk/parity/agent-boundary tests.
- `MNQ-Pilot/tests/test_order_intents.py`: offline durability, fault and reconciliation tests.
- `docs/M5-RISK-EXECUTION.md`: design, ownership, evidence and limits.
- `docs/CURRENT_ARCHITECTURE.md`: implemented risk/execution boundaries.
- `docs/MIGRATION_ROADMAP.md`: M5 result and remaining activation gate.
- `docs/SESSION-HANDOFF.md`: checkpoint and next-phase precautions.

## Next phase

M6 research platform, after user approval: immutable candidate/feature records,
independent outcomes, MAE/MFE, realistic account simulation, experiment registry,
chronological leakage-aware walk-forward evaluation and controlled shadow
comparison. Use Astra Medium for research methodology and evidence integrity.
Broker adapter integration/activation is a separately scoped controlled Practice
validation task, not an automatic side effect of M6. M6 has not started.


## Phase completion — September 28, 2026, 14:07 HST

**M5 implementation and offline acceptance COMPLETE. Broker activation remains
separately gated.** Implementation commit
`c971920bd6ed4450d35035bbd6726bdae31022c5`, branch
`codex/m5-risk-execution`, is published to the matching upstream in the verified
private GitHub repository. [CI run 36501214163](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36501214163)
passes all four Windows/macOS Python 3.11/3.12 jobs on that exact commit:
**541 passed / 0 failed / 0 errored / 0 skipped per job**.
Final local full-suite time: 34.202 seconds, Windows Python 3.12.10.

Local and remote implementation HEAD matched and the tree was clean after push;
this documentation-only checkpoint records the evidence. No merge, history rewrite,
runtime-data publication, database migration or authenticated broker operation.
The index/history scan found zero forbidden paths, tracked ignored files or
secret-pattern candidates; pattern scanning is not proof against every secret.
M6 has not started. Live/native execution certification is not implied by these
results, including the offline macOS results.

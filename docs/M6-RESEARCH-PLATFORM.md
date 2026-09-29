# M6 research platform

## Approved design

M6 adds an offline research entry point; existing dashboard, adaptive selector,
strategy, risk and execution paths remain unchanged. The new broker adapter is
disabled and unwired. Practice integration/certification is a separate gate.

One chronological, contract-identified trade recording generates the shared
Market.signals candidate stream. Each emitted candidate is recorded with its
signal-time features, receipt identity, configuration and source versions before
any outcome. Independent hypothetical trackers allow overlapping candidates;
a separate account engine consumes the same stream with existing capacity,
session, loss, sizing and cooldown rules. Evaluation policy is explicit and
independent of session selection. Both reuse Engine/PaperExecutionMixin; no
second signal, sizing or fill implementation is introduced.

Dedicated append-only evidence storage records definitions, runs, observations,
outcomes and failures. It never migrates the application's runtime databases.
Unknown-provenance and candle inputs are rejected by this new trade evaluator;
the older, explicitly approximate candle backtester remains available.

Outcome tracking ends at the existing exit, a declared maximum holding horizon,
or censoring on recording end/gap. A local receipt gap, connection change or
stale interval cannot generate a hypothetical fill across absent data. MAE/MFE
use observed trade prices, explicitly not executable bid/ask or queue evidence.
Independent outcome distributions never appear as account equity. Account
drawdown is marked to observed prices and invalidated by unresolved open exposure.

Chronological folds use training-only transforms, validation-only threshold
selection, outcome-horizon purging and embargo. A frozen final holdout is kept
outside development folds and consumed once in the local registry. Repeated
runs/overlapping trials are dependent evidence, not additional independent
samples. Controlled shadow comparison is observational and cannot promote.

Resource bounds fail a run visibly and retain its failure evidence; they do not
silently discard candidates. No authenticated provider call is needed for M6.

## Verification and limitations

Local offline acceptance: **576 passed / 0 failed / 0 errored / 0 skipped**,
Windows Python 3.12.10. This includes 35 new tests for overlapping candidate
tracking, preserved baseline account fills/costs, source identity, data gaps,
censoring, horizons, immutable observations, retained failures, ownership checks,
SQLite cleanup/concurrent clients, receipt-time leakage, purging/embargo,
holdout reuse and shadow pairing. The existing strategy characterization suite
also passes. Both CLI help paths and a disposable 1,800-print synthetic CLI smoke
run pass; that smoke has zero emitted candidates, while separate end-to-end
integration tests exercise nonempty candidates/outcomes. No real research edge
or authenticated provider behavior is claimed. Implementation commit `58b8aa85e860c3420dbcbadd7036b38d893aa7e9` is pushed to
`origin/codex/m6-research-platform` in the verified private repository. All four
Windows/macOS Python 3.11/3.12 jobs pass **576 tests each, zero failures/errors/skips**
on that exact commit ([CI 36503713738](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36503713738)). macOS offline behavior is CI-tested;
authenticated provider/macOS or Practice certification is not claimed. M6 offline
infrastructure is accepted. A documentation-only checkpoint records this evidence.
Local and remote matched with a clean tree after the implementation push; no
merge, force-push, runtime database or recording publication occurred.

## Entry points and evidence contract

Run from `MNQ-Pilot/` with its configured Python environment:

```text
python -B tools/run_research.py exports/identified-contract.csv --report reports/m6-run.json
python -B tools/validate_research.py reports/m6-run.json --plan research-plan.json --output reports/m6-validation.json
```

The first command defaults to `data/m6-research.sqlite`, NY session, continuation
signals, and a 3,600-second maximum holding horizon measured from entry. Session,
strategy, predeclared scalp profile and horizon are explicit options. The input
must be an identified trade-print export. Credentials and environment secrets
are not loaded. Existing reports cannot be overwritten. The default evidence
store and report paths are Git-ignored. Preserve this store when comparing runs.

The second command requires a predeclared JSON plan with `holdout_start`, `folds`,
`embargo_seconds` and `min_samples` (default 20). Each fold has `name`,
`train_start`, `train_end`, `validation_start`, `validation_end`, `test_start` and
`test_end`, using timezone-aware ISO timestamps. Windows/macOS use the same API.
Choose these dates before inspecting results. Source report integrity, source
file hashes, dataset identity and the plan are registered before fitting. A
validation failure is retained rather than silently omitting the experiment.

`pilot.research_platform` provides frozen `ResearchPolicy` and
`CandidateObservation`, `evaluate`, `run_recording` and `validation_rows`.
Observations contain signal vectors with names/units, diagnostic per-feature
readiness, contract/receipt identity, event and availability times, configuration
hash and rejection context. Run definitions hash all Python source owners,
including extracted sizing and paper-fill modules. Outcomes are separate and
append-only through `EvidenceStore`; successful/failed run transitions are also
recorded. The store validates its ownership/schema before accepting an existing
database and explicitly closes SQLite resources.

`validation_rows` uses receipt availability times for chronological partitioning;
backdated market timestamps cannot make a label available before its receipt.
Execution simulation itself retains the legacy event-time paper-fill policy and
does not claim real latency, queue position or executable quote accuracy.
`research_independent` applies each candidate's fresh per-trade budget without
daily portfolio stop rules. `account_simulation` keeps those rules and a single
position/pending slot. Both preserve selected session restrictions. The new mode
does not silently change the legacy session-dependent research UI.

Results separate `candidate_rejected`, `portfolio_excluded`, `unfilled`, `closed`
and `censored`. Source gaps reset warmup and censor active trackers before any
post-gap fill. An account with censored open exposure or pending entry remains invalid for the
rest of that run; its complete equity/drawdown is withheld. Independent trackers
can resume after new warmup. End-of-data open positions are also censored.
Descriptive metrics include net expectancy, profit factor, average R, fees,
sample dispersion, status counts and strategy/session strata. Regime is honestly
unavailable. Only valid account simulations report account equity/drawdown.

`pilot.research_validation.walk_forward` reuses the existing logistic fitter;
its normalization is fitted on training rows only and its threshold is selected
on validation rows only. It purges incomplete horizons at each partition cutoff,
supports an embargo, rejects overlapping test windows and excludes the final
holdout. Censored/rejected/unfilled outcomes are counted but not training labels.
The default minimum support is a guard, not a claim of statistical adequacy.

For final holdout evaluation, use `EvidenceStore.freeze_holdout(name, definition)`
with dataset SHA-256, `start`, `end`, frozen `model` and `threshold`, then
`evaluate_final_holdout(store, name, experiment_id, model, threshold, rows_loader)`.
The loader is invoked only after consumption. Use the registered dataset and
filter its rows to the frozen interval; independently verify the input hash.
The store cannot police external copies, manual prior inspection or dishonest
loaders. Keep final-holdout source data outside exploratory outputs until this
step. A consumed holdout cannot be reused for tuning.

`compare_shadow` compares matched closed outcomes for the same candidate and
feature observations. It produces paired descriptive differences and cannot
promote a model. It is a comparison primitive, not evidence that a challenger
has completed live forward-shadow validation. Any filtering or changed portfolio
decisions still require a new account simulation before promotion.

## Boundaries

- No existing runtime database migration or broker call is part of M6.
- No new production strategy, risk rule, fill rule or adaptive selector is wired.
- Unknown-provenance/candle recordings cannot enter the new tick evaluator.
- Complete exchange continuity is not inferred from local receipt sequences.
- Missing data, sparse histories and small samples can leave runs unusable.
- Outcome distributions are dependent; no IID confidence interval or deployable
  equity is inferred from overlapping hypothetical trades.
- Frozen-holdout enforcement is local to the preserved evidence store.
- Scientific validation on adequate real data, live forward shadow, promotion
  review and M5 Practice certification remain separate requirements.


## Exact files changed

- `AGENTS.md`
- `MNQ-Pilot/pilot/research_evidence.py`
- `MNQ-Pilot/pilot/research_platform.py`
- `MNQ-Pilot/pilot/research_validation.py`
- `MNQ-Pilot/tests/test_research_evidence.py`
- `MNQ-Pilot/tests/test_research_platform.py`
- `MNQ-Pilot/tests/test_research_validation.py`
- `MNQ-Pilot/tests/test_research_workflow.py`
- `MNQ-Pilot/tools/run_research.py`
- `MNQ-Pilot/tools/validate_research.py`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`
- `docs/M6-RESEARCH-PLATFORM.md`

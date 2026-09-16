# MNQ PILOT engineering instructions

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

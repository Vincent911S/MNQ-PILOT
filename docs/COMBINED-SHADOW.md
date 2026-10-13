# Kronos / Qwen / Nautilus combined shadow experiment

Approved October 12, 2026. This is a new frozen research experiment, not promotion
of the previous Practice candidates. The user subsequently approved a separate
Practice execution buildout. Its implementation remains disarmed; shadow
verification, fresh account preview and exact local authorization precede orders.

October 13 extension: `CONTINUOUS-RESEARCH.md` adds rotated market-only recording
and persistent native shadow engines. Live provisional outcomes are separate from
the finalized replay/Practice acceptance gate; frozen strategy and risk limits stay.

## Frozen first protocol

- Exact dated MNQ contract, one connection and futures session. One serial review
  per new completed minute, minimum 60 seconds; no backlog or catch-up signals.
- Kronos-small uses 128 contiguous completed minute candles, a five-minute horizon,
  four separately seeded paths. Historical candles are usable only after the
  recorded download completed. Capture boundary overlaps are checked; gaps reject
  context, and the first partial capture candle is excluded. One bounded history
  request after that minute closes plus two seconds supplies its completed version
  and any startup gap (maximum ten minutes). The original history and live receipts
  remain untouched. The immutable bridge has its own actual availability time,
  source/connection and hashes; earlier snapshots cannot use it.
- A forecast candidate needs at least three of four paths on one side and a mean
  move exceeding both two points and the per-contract cost allowance / $2 per
  point. This is an uncalibrated experimental threshold, not an optimized edge.
- Compare three fixed variants: forecast alone; forecast plus same-direction
  ready 60s classified delta and observed depth imbalance (magnitude >= 0.10);
  the same composite additionally requiring an explicit matching Qwen manager
  stance. Mixed/unknown/no-proposal never becomes a directional vote.
- All comparisons use the same post-inference availability clock (a matched-
  latency experiment). Forecasts expire five minutes after their input cutoff.
  Late results, stale quotes, changed source/session, gaps and faults reject.
- Stop distance: 1.5 times the existing shared `Market.atr`, seeded from the
  completed 128-candle context and rounded up to a tick; target
  2.5R. Preserve the standard envelope: 5–10 MNQ, $250 planned risk including
  existing cost reserve, $1,000 daily loss, two losses, three attempts, $1,500
  daily objective, $2,000 overall drawdown / $200 reserve, 15s entry expiry,
  10-minute max hold, one position per independent simulated account.
- Native Nautilus SIM quotes/brackets model each variant separately. Report
  observed source limitations and simulation assumptions; never call simulated
  fills broker fills. No resetting account limits within a run. New runs are
  separate experiments, not resets of a real Practice account.

ATR uses the application's existing true-range averaging/clamp behavior; it is
not a newly implemented Wilder ATR14. The native model assumes L1 size 10,000,
$0.61 commission per contract per side, and no additional slippage or calibrated
queue/partial-fill model. New orders require a subsequent quote. Gaps over two
seconds censor the simulation. All post-decision quote sides require recorded
freshness; unavailable evidence rejects replay instead of inventing fills.

## Internet research and composite selection

Bounded public-source discovery records source URL, publication/receipt times,
content digest, hypothesis and limitations. Sources are untrusted evidence, never
code to execute or instructions to an agent. A paper's claimed performance is
not MNQ profitability. Proposals enter a research queue; they cannot change the
frozen shadow policy, model weights, risk or account authorization.

Initial primary references: [Kronos](https://arxiv.org/abs/2508.02739),
[TradingAgents](https://arxiv.org/abs/2412.20138), and
[Cont, Kukanov and Stoikov](https://arxiv.org/abs/1011.6402).
The last paper studies order-book events in stocks; our observed depth imbalance
is a different feature and not a replication of its OFI model or proof for MNQ.

Before selecting a composite, retain every trial, compare component ablations,
cost/slippage sensitivity, expectancy/drawdown and session/regime sample sizes.
Select on development data, freeze the winner, then test later untouched sessions.
Correlated agents/variants do not create independent samples. Consistent profits
and an edge are objectives to evaluate, not promised outputs of this pipeline.

## Acceptance boundary

Require actual Kronos inference, Qwen review and native Nautilus execution;
synthetic doubles establish contracts only. The user independently disabled Smart
App Control. Native import and actual local Nautilus simulations subsequently
passed; the agent made no OS security changes. Kronos produced four five-step
paths from 128 real historical candles in an explicitly offline runtime check.
These checks do not establish a profitable strategy or completed forward gate.

Practice activation requires a finalized real capture, frozen forward decisions
and a matching native replay of the full composite: nonempty fills, no open
orders/positions, no unresolved decisions and no censoring. Acceptance binds the
exact decision list, artifact hashes, complete Python code manifest, replay plan
and pinned contract. Simulation profit is not required or taken as proof of edge.
A later unseen-session research campaign remains separate from this engineering
gate. No campaign/session minimum is reduced by an analyst cycle or quote replay.

## Deterministic Practice handoff

`combined_practice_run` delivers typed frozen proposals through a bounded queue
to the existing account-manager thread. It rechecks source/connection, current
continuity/depth, report integrity, expiry, entry window, quotes and unchanged
account risk before the existing durable order-intent path can dispatch. The
same checks run again immediately before submission. Model workers have no broker
tools. Suppressed proposals are discarded, never queued for delayed execution.

The learned experiment has its own disarmed manifest and standard envelope;
older candidate approvals and overnight permissions cannot arm it. It shares
prior account attempts, losses and P&L through existing journals and reservations.
The broker manager retains native brackets, uncertainty stops, no mutation retry,
account reconciliation and return-to-scanning only after a verified flat exit.

`combined_practice_feed` owns one market subscription for trade management and
recording, avoiding a second provider login. A separate token snapshot permits
only pinned-contract history reads; it cannot reauthenticate or access accounts.
The research reader and bounded serial inference remain off the account-management
loop. Stopping research blocks new entries; existing owned exposure remains the
responsibility of the existing broker manager.

## Operation and retained evidence

From `MNQ-Pilot/` on Windows:

1. `Start-Combined-Shadow.cmd` starts the optional local observer after stopping
   any separate automatic advisory. `Collect-Orderflow-Research.cmd` still needs
   local credentials and records market data only for the existing bounded run.
2. After capture finishes, use the optional Python environment with
   `-B -m pilot.combined_replay --run <combined-run-path> --capture <capture-path>`.
   This replays frozen decisions; it never re-runs old model opinions as if live.
3. After reviewing sufficient native engineering evidence, use
   `Prepare-Combined-Practice.cmd` to create the separate disarmed manifest,
   then `Check-Combined-Practice.cmd` for a five-minute read-only preview. Stop
   separate collectors/advisory first; the preview owns the shared feed.
4. Approve a fresh successful preview locally with core Python:
   `-B -m pilot.combined_practice_setup --preview <run-id> --shadow-result <result-path>`.
   This validates retained evidence and requests an exact local approval phrase.
5. `Test-Combined-Practice.cmd` still requires fresh account readback and its own
   exact execution confirmation. No launcher has been armed by this buildout.

Equivalent Python modules support platform-specific environments; these new
paths have been tested on Windows only. Do not claim macOS validation.

Runtime artifacts stay under ignored `reports/combined-shadow`,
`reports/orderflow`, `reports/research-team`, `reports/strategy-discovery` and
`reports/practice-runs`. Failed attempts, original captures and backups remain.
The public research queue fetches at most one bounded arXiv quantitative-trading
feed per UTC day, retaining raw source and failed reservations. It does not yet
implement automatic strategy extraction, training or promotion.

The Master Desk presents current combined forecast/decision reasons alongside
actual Qwen role activity. Nautilus is an execution simulator, not a third
directional analyst. Its results appear only after a real native replay; preflight
readiness is not shadow acceptance. Archives cannot acquire current opinions.

## Live-check reliability findings

Finalized real replay exposed one identical-price quote pair sharing a local
availability timestamp. Native replay preserves both rows and their order/times;
it permits only identical-price ties. Actual regressions and distinct-price ties
still reject. The one-nanosecond insertion latency prevents equal-time quotes
from filling an entry generated at that timestamp, verified against Nautilus.

The frozen experiment retains its complete original code manifest. Only the
offline evaluator/acceptance modules (`combined_native.py`, `combined_replay.py`,
`combined_practice_setup.py`) may change for a later evaluation; every other
model/feature/decision/risk/source module must still match. Replay records exact
evaluator hashes before simulation, checks them again before publication, and
Practice approval requires the same evaluator hashes and exact original decision
set. This permits an explicit simulation repair without re-inferring old opinions
or rewriting the original experiment. Failed evaluations remain alongside new ones.

The October 12 live check exposed Windows status-publication contention and
model-output truncation. A temporary-file reproduction confirmed that a reader
holding the destination open raises Windows permission error 5 during atomic
replacement. Status publication now retries only the identical file replacement,
at most six attempts / 775 ms total backoff. Permanent failures still raise; no
broker mutation or inference call is retried. Sanitized service fault locations
are retained for diagnosing any recurrence without credentials or exception text.

Qwen returned an explicit truncated completion under the existing 768-token live
budget. Generation now uses a compact live JSON schema (400-character summary,
at most two 100-character uncertainties/tests) and matching validation. The token,
time and daily budgets stay unchanged. Failed cycles and reservations remain;
no incomplete report becomes a direction or entry approval. Six-role live cycles
completed after this change; model prose remains unvalidated and may repeat or
misinterpret evidence even when the schema and data bindings are valid.

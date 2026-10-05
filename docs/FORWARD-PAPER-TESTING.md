# Frozen-candidate forward paper research

Authorized October 4, 2026 HST after the bounded Practice test. This is an
isolated live-market-data research phase, not broker activation or promotion.
Starts from `ec813bf` on `codex/forward-paper-testing`. Astra Medium applies to
receipt timing, continuity and paper/replay integrity. No strategy parameters,
production dispatch, risk rules or broker execution code are changed.

October 4 update: the user explicitly requests starting now without NY-hour
restriction. The launchers now select `--session all`, a separately labeled
extended-session experiment. The CLI default remains `--session ny` for baseline
comparison. Version v2 records the selected session and replays it identically.
Do not pool these outcomes with NY-only results as the same experiment.

## What runs

`MNQ-Pilot/Start-Forward-Paper.cmd` starts the separate `pilot.forward_live`
process. On macOS use `bash Start-Forward-Paper.command` with the native virtual
environment; macOS has not been tested for this phase. The operator enters
credentials locally. The client permits only authentication and contract
discovery REST calls; the acknowledged market WebSocket supplies trades.
Account access and every broker mutation are denied at both call and transport
boundaries. Existing Practice launchers are not used.

All eighteen original frozen candidates are checked in as parameter-only records
in `MNQ-Pilot/config/forward-shortlist.json`. Their IDs are unchanged; none was
selected anew using the latest results. `forward-settings.json` freezes the
Config fields from the identified-history evaluation, including its costs and
existing paper account controls. No adaptive learning or parameter tuning runs.
The study is not the requested dated $50K Combine/Express Funded simulator.

Each candidate has a separate in-memory paper account/journal. A new process
creates a new exclusive output directory and fresh accounts; it cannot resume
an old balance/position or overwrite a prior run. Therefore separate runs are
session-isolated research, not one continuous multi-day account path. All prior
successful, losing, interrupted and censored evidence must be retained.

## Features and execution

The existing `observe`/`signal_for` calculations consume only completed observed
one-minute bars through shared CandleMarket features (including HLC3 VWAP).
The first partially observed minute is excluded. Signals preserve the feature
completion time and carry contract, connection, local receipt sequence, provider
time and receipt time. The sequence is not an exchange sequence and does not
establish provider completeness. Raw candidate observations are retained even
when account guards prevent a trade decision.

Existing Engine/PaperExecutionMixin owns sizing, risk gates and fills. A paper
entry needs a later eligible print after the decision receipt time; it cannot
fill retroactively at an already-observed minute open. Configured slippage,
commissions, expiry and trade-through targets remain in force. This differs
explicitly from earlier OHLC next-open/stop-first simulations. It does not model
queue priority or certify spread/slippage, and provides no actual broker fills.
Drawdown uses minute-sampled paper equity, not maximum intratick drawdown.

No historical warm-start or provider cache is used. In NY mode, start before
09:30 New York for full opening-range/VWAP coverage; entries are 09:35–11:30 NY.
In extended mode, rolling features warm up immediately from complete observed
minutes and may generate evening entries. The existing `all` paper preset uses
an 18:00 NY VWAP anchor; a later start does not invent missing anchor history.
The fixed opening-range hypotheses still need their 09:30 NY window. These
candidates may remain unavailable tonight. All mode retains existing paper
account limits (it is NOT independent-trial mode), blackouts and conservative
15:55 cutoff/reopening at 18:00 NY. The coverage calendar additionally rejects
unverified or closed sessions; holiday/expiry limitations remain unchanged.

## Continuity and bounds

All mutable research state has one consumer owner. The socket worker only
enqueues typed events/control boundaries into a bounded 10,000-record queue.
Provider age uses the frozen stale_seconds setting; future tolerance is one
second and consumer queue delay is at most two seconds. Regressing timestamps,
duplicate receipt sequences, wrong identities, stale inputs and receipt silence
cannot silently enter the execution engine.

A flat candidate cancels pending entries and rewarms after a break. An open
candidate is censored for the remainder of that run: its exposure is preserved,
no invented exit/P&L is used for scoring, and it never resumes across a reconnect.
A silence boundary is conservative; it does not prove exchange packet loss.
Stopping with open exposure is also censored. Pending entries expire at run end.

Default run: 20 hours, at most two million queued records; NY mode also stops at observed RTH end.
CLI bounds are at most 24 hours/two million records. Overflow stops the run;
it never silently drops data and continues. The stop file reports unprocessed
queue records. Keep the computer awake and network available. An extended run
can simulate entries during verified available overnight hours after warmup.

## Evidence and replay

Each ignored `MNQ-Pilot/reports/forward-paper-<timestamp>-<id>/` contains:

- Immutable `plan.json`: all candidates, settings, source hashes and run bounds,
  written before local authentication or observing outcomes.
- `contract.json`: pinned active contract/tick specifications.
- `inputs.jsonl`: accepted and rejected receipts, processed times and boundaries.
  Flush/fsync occurs at least once per consumer loop second. A crash can lose a
  final buffered tail; an unfinalized/crashed run cannot be called complete.
- Atomic `status.json` every thirty seconds: observations, decisions, simulated
  trades, sample sizes, costs, net expectancy, profit factor, equity and censoring.
- Immutable `FINAL.json` and `STOPPED.json`: final status, reason, raw-input hash
  and pending queue count. No final artifact means interrupted/incomplete.

No market recordings or runtime DBs are modified. Credentials remain in memory
and are cleared on shutdown; no authenticated exception prose is saved.

For a finalized run, from `MNQ-Pilot/`:

```
.venv\Scripts\python.exe -B -m pilot.forward_replay reports\forward-paper-<run>
```

Replay requires unchanged recorded source hashes, calendar and input hash. It
uses the same receipt/processing-time gates. It writes `REPLAY.json` exclusively;
it never adds an independent observation. Paper trade UUIDs are execution-local;
compare economic fills, times, fees, metrics and rejection decisions, not UUIDs.

## Acceptance and remaining gates

Implementation is offline-tested; real-provider forward operation and a complete
NY session are not yet evidenced. Initial operational acceptance requires a
pinned contract, acknowledged live prints, truthful warmup/coverage, all eighteen
candidate reports, no broker mutations, nonempty simulated fills when qualifying
signals occur, and matching economic replay results. Do not manufacture a trade
to meet this check. Preserve zero-trade and censored sessions equally.

Research remains descriptive. At least twenty eligible sessions/thirty trades
per candidate is the earlier support floor, not proof of edge; review leakage,
cost sensitivity, losses and coverage before proposing further evaluation. Do
not retune during collection or promote automatically. Dashboard integration,
cross-run account continuity, broader history and dated prop modeling remain
separate work. The standalone status file/console are the current viewing path.

The Practice test did fill and close one MNQ with observed native brackets and
five final empty exposure readbacks. Its result remains REVIEW_REQUIRED for
the market-validity trigger and fee reconciliation. The user attributes the
extra $0.50 to commission; that is recorded as operator explanation, not a
verified API fee mapping. This does not block broker-disabled paper research.

## Offline verification and changed files

Windows Python suite: **744 passed, 0 failed, 0 errored, 0 skipped**. Sixteen new
tests cover transport denial, frozen identities, stale/future/queued inputs,
partial-minute exclusion, prefix feature parity, decision receipt eligibility,
reconnect censoring/rewarm, calendar restrictions, incomplete shutdown, duplicate
and out-of-order records, finalized capture/replay/tamper rejection, and nonempty
tick-paper economic replay with account gates. A synthetic 6,000-input/eighteen
candidate consumer benchmark took about 2.7 seconds locally; this does not
certify provider throughput or disk/network latency. No macOS run is claimed.
Extended-mode tests additionally verify evening paper entries, retained account
gates, unavailable VWAP anchor, maintenance/blackouts and mode-preserving replay.

New application files: `pilot/forward_paper.py`, `pilot/forward_live.py`,
`pilot/forward_replay.py`, `tests/test_forward_paper.py`,
`config/forward-shortlist.json`, `config/forward-settings.json`,
`Start-Forward-Paper.cmd`, `Start-Forward-Paper.command` (all under MNQ-Pilot).
Updated root documentation: AGENTS.md, docs/CURRENT_ARCHITECTURE.md,
docs/MIGRATION_ROADMAP.md, docs/SESSION-HANDOFF.md, plus this new runbook.

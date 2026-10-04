# Offline strategy-family research search

October 3, 2026 HST. User explicitly approved researching and testing new
strategies inside MNQ PILOT after the first three baseline models lost money.
This authorizes offline hypotheses and parameter experiments, not live strategy
replacement, broker activation or promotion. Research design warrants Astra Medium.

## Research findings and source quality

The literature suggests testable families, not a transferable "best MNQ strategy."
The implementations below are new hypotheses inspired by broad mechanisms; they
are not exact replications of the cited papers.

| Primary source | What supports further investigation | Boundary for this project |
| --- | --- | --- |
| [Moskowitz, Ooi and Pedersen: Time Series Momentum](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum) | Past own returns predicted returns across a diversified futures/forward sample. | Their long lookback and holding horizon do not validate minute-scale MNQ pullbacks or channel breakouts. |
| [Gao, Han, Li and Zhou: Market Intraday Momentum](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2440866) | The early market return predicted the final half-hour in their ETF sample, with conditional variation. | A candidate for a later afternoon experiment; our current configured entry window ends at 11:30 ET. No afternoon strategy was silently substituted. |
| [Holmberg, Lonnback and Lundstrom: Assessing the profitability of intraday opening range breakout strategies](https://www.usbe.umu.se/digitalAssets/195/195397_ues948.pdf) | The indexed abstract reports positive results for an ORB formulation in crude-oil futures. | Different instrument and rule formulation. Full PDF retrieval failed; only the indexed abstract was available. Our fixed-window ORB is not that paper's exact method. |
| [Boyarchenko, Larsen and Whelan: The Overnight Drift](https://www.newyorkfed.org/research/staff_reports/sr917) | Equity-return reversals and overnight behavior relate to earlier demand shocks. | Does not establish an intraday VWAP or band-reversion edge. Overnight testing needs separately approved session methodology and adequate overnight data. |
| [Bailey et al.: The Probability of Backtest Overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf) | Large searches can select noise; the paper develops a framework for evaluating selection overfitting. | We retain trial counts and losers, freeze selection before later evaluation, and do not claim significance. PBO/deflated-Sharpe estimates are not fabricated from four training days. |
| [CME Micro E-mini product overview](https://www.cmegroup.com/education/courses/micro-e-mini-futures/micro-e-mini-futures-products-overview) | MNQ's $2 point multiplier differs from the larger NQ contract. | Shared MNQ pricing/cost conventions are retained; other-index study returns cannot be copied into MNQ dollars. |

VWAP-distance and rolling-band reversals are explicitly practitioner hypotheses
in this screen. No reviewed source proves these particular formulas profitable.
News, footprint/imbalance, absorption, cross-market pairs, previous-day profile
and overnight-gap families were considered but deferred because their necessary
historical inputs are not established by this candle cache. Neural fitting on
this sample would add flexibility without credible independent evidence.

## Frozen search definition

`offline-family-grid-v1` contains **3,456 parameter configurations**, 576 per family:

1. Opening breakout: completed close crosses the fixed opening high/low plus buffer.
2. Opening reversal: prior close outside that range, then a completed close back inside.
3. Channel breakout: close exceeds the preceding N-bar high/low plus buffer.
4. EMA pullback: prior fast/slow alignment, touch of prior fast EMA, directional close.
5. VWAP reversion: displacement from complete session VWAP, reversal candle and low
   preceding directional efficiency. Exits use fixed R, not a claimed VWAP fill.
6. Band reversion: displacement from the prior-window mean in standard deviations,
   followed by a candle directed back toward the mean.

Each family varies lookback/opening duration 5/10/15/30, buffer 0/0.25/0.5,
stop distance 0.5/0.75/1/1.5 ATR, target 1.5/2/2.5/3R, and both/long/short.
Buffer units: ATR for range/pullback hypotheses, additional ATR above one ATR for
VWAP displacement, additional standard deviations above 1.5 for band displacement.
Lookback is the prior efficiency window for VWAP, prior mean/deviation window for
bands, channel width in bars, and fast EMA period (slow is twice fast) for EMA.

All hypotheses require at least max(16, N+1) contiguous completed bars; EMA also
requires 2N. ATR uses the existing implementation and must be at least two points.
These are declared research warmup rules, not universal calendar readiness claims.
The opening window must be complete from 09:30; VWAP must have its observed anchor
at 09:30 without a later reset. No premarket bars or invented trade delta are used.

Development dates: September 1–4, 2026. Later comparison: September 8–10.
September 7 excluded for holiday uncertainty; September 11 onward not searched
in this run. These dates have previously been exposed to research, including the
first baseline. Consequently this later comparison is **not an untouched holdout**.

Select at most three configurations per family using only development results,
requiring at least three closed trades. The ordering is net after an additional
two ticks per side minus sampled equity drawdown, then net, then stable ID.
Three trades only permits descriptive inclusion; it is not scientific support.
The actual IDs are saved before later outcomes are calculated. Later results do
not rerank or refit them. A second later-date run increases actual simulated
slippage by two ticks, including its effect on entry rejection and sizing.

The plan also records conservative support floors of 60 development sessions/100
trades and 20 later sessions/30 trades. These are proposed screening minima, not
proof of adequacy, and this exploratory tool unconditionally prohibits promotion.
Known provenance, audited coverage, independent history, multiplicity-aware
evaluation, forward shadow and explicit review remain separate gates.

## Architecture and execution boundaries

New modules are imported only by a standalone offline tool and tests.
`research_strategies.py` owns frozen variant definitions and causal observations.
It reuses shared CandleMarket ATR/VWAP and the existing EMA implementation.
`strategy_search.py` owns bounded trial orchestration and artifacts; ResearchEngine
subclasses CandleEngine and retains Engine.scan, risk planning, paper fills and
account controls. The custom market supplies hypotheses, not alternative fills.
Existing production modules and dashboard strategy selectors are unchanged.

Each trial starts a separate fresh account with the existing config, including
the scalp $50 risk cap, loss/capacity/session safeguards and next-bar-open entry.
Daily limits are not removed to improve results. Current costs and target
trade-through/stop-first OHLC policy remain. These are legacy account rules,
**not the requested dated Topstep Combine/Express Funded payout simulator**.

Missing intervals reset features and cancel pending entries. Open exposure at
a gap or dataset end censors the account trial, withholds scored metrics and
preserves the unresolved position. No fictitious end/gap fill is credited.
Closed partial outcomes remain separately labeled for audit. ATR/VWAP entry
observations are cached causally across exit variants; future outcomes are never
part of that cache. No M6 provenance restriction is relaxed.

Every trial retains parameters, initial signal/rejection observations, final
decisions, fills and curves. Failures are retained in the trial ledger; interrupted
searches have a FAILED record. New output directories and exclusive file creation
prevent overwriting earlier evidence. The input hash is checked afterward.
The source manifest records module hashes. No runtime database is opened for
writing; each trial explicitly closes its private in-memory journal.

Limitations: OHLC cannot establish executable spread, queue order, true intrabar
drawdown or ordered MAE/MFE on entry/exit bars. Those excursion metrics remain
unavailable. All grid variants are dependent trials, not independent evidence.
No neural network, autonomous strategy invention, PBO, statistical alpha claim,
portfolio blending or Monte Carlo pass probability is implemented by this run.

## Running and preserving evidence

From `MNQ-Pilot/`, with the existing environment:

```text
python -B tools/search_strategies.py data/history/fbde3df404083c11.csv --output ../reports/strategy-search-20261003 --development 2026-09-01 2026-09-02 2026-09-03 2026-09-04 --confirmation 2026-09-08 2026-09-09 2026-09-10
```

Use a new output directory for a rerun; previous results cannot be overwritten.
`plan.json` precedes trials, `trials.jsonl` records all statuses, per-ID files hold
full evidence, `shortlist.json` freezes selections, and confirmation/stress files
record later outcomes. `summary.json` collects results. All raw artifacts remain
under ignored `reports/`; preserve that folder locally. No market data or secrets
are committed. Source is the same unverified legacy cache as the first baseline.

## Completed exploratory results

All **3,456** configurations were attempted: **0 failed**, **367 censored**,
**3,089 with scoreable account paths**. Of those, **867** had positive development
net P&L. Eighteen development-selected configurations received later-date and
higher-slippage evaluations; **four of eighteen** had positive later-date base
net P&L. Two of those four are closely related channel configurations producing
identical outcomes; they do not constitute independent confirmation.

The table reports the highest development-score configuration per family, chosen
before later results. P&L includes configured costs. Samples are four development
days and three later days, not equal-duration or independent full holdouts.

| Development-selected family leader | Development net / trades | Later net / trades | Later net with higher simulated slippage |
| --- | ---: | ---: | ---: |
| Opening breakout | $367.00 / 3 | $0.00 / 0 | $0.00 |
| Opening reversal | $108.50 / 4 | -$33.00 / 1 | -$35.00 |
| Channel breakout | $620.00 / 11 | -$7.50 / 5 | $6.50 |
| EMA pullback | $180.50 / 8 | $196.00 / 8 | $70.00 |
| VWAP reversion | $291.50 / 9 | $16.50 / 7 | -$35.50 |
| Band reversion | $227.50 / 3 | -$101.00 / 3 | -$95.00 |

The EMA leader (`a91badb824c239379ac7`) is long-only, EMA10/20, zero
alignment buffer, one ATR stop and 1.5R target. It warrants additional independent
testing, not activation. Later sampled drawdown was $66.50, win rate 62.5%,
profit factor 3.178 and average net R 0.697 over only eight trades. Higher-slippage
testing had six trades because execution checks can change accepted entries.

The second/third development-selected channel candidates (`b7bb337da979cb0072d5`
and `1e03e87c9d9aacd905ce`) used both directions, zero buffer, 10/15-bar lookback,
1.5 ATR stop and 2R target. Each recorded $586.50 over nine development trades,
then $136.50 over three later trades ($99.50 under higher slippage). Their matching
outcomes illustrate parameter dependence, not two independent strategy discoveries.

Higher slippage can occasionally improve a run's dollar result because fixed-risk
sizing reduces quantity or an entry is rejected. Thus the actual stress rerun
is not a monotone fixed-fill penalty. Both the fixed-fill penalty used for ranking
and the resimulated stress outcome are retained and distinguished.

Input RTH rows: 1,439 development and 1,105 later. Incomplete sessions remain;
no interval interpolation or contract identity was invented. All results fail
the data-quality and sample-support requirements for promotion. No final holdout,
rolling walk-forward, profitable portfolio, alpha or prop pass rate is claimed.
The initial three-strategy benchmark and these new rules are different experiments;
their P&Ls must not be read as a like-for-like performance improvement.

## Final verification and changed files

Windows full suite: **728 passed, 0 failed, 0 errored, 0 skipped**, including eleven
new research tests. They cover every new signal family, prefix causality, complete
opening-window requirements, partial VWAP rejection, next-bar fills/costs, gap/end
censoring, fixed selection, retained failures, source/config preservation and
no-overwrite behavior. macOS was not executed for this change. No UI code changed.

Changed files:

- `AGENTS.md`
- `MNQ-Pilot/pilot/research_strategies.py`
- `MNQ-Pilot/pilot/strategy_search.py`
- `MNQ-Pilot/tools/search_strategies.py`
- `MNQ-Pilot/tests/test_strategy_search.py`
- `docs/STRATEGY-SEARCH.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

Branch: `codex/strategy-research-search`, based on `6dcc1b3`. No existing trading
logic/configuration, runtime database, credentials or broker behavior changed.
No merge, order, service activation or production promotion is part of this work.
Raw artifacts are local only. Recommended next work is verified historical data
acquisition and predeclared broader evaluation of the frozen candidates, then
the dated Topstep account simulator; not more optimization of these seven days.

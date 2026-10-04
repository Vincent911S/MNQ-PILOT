# First provisional backtest baseline

Run: October 3, 2026 HST / October 4, 2026 01:42 UTC.
Application revision: `327df6f8a684ddd332c9ce04ffb945f7b1d862ef`.
Report branch: `codex/first-backtest-baseline`.

## Scope and conclusion

The user authorized starting backtesting. Three existing scalp models were run
without parameter tuning, using the existing candle backtester and account
limits. None was profitable on this small development sample. These results are
a provisional diagnostic benchmark, not validated MNQ alpha, a portfolio result,
a Trading Combine pass estimate, or Express Funded payout evidence.

The legacy OHLC cache has no verified provider or contract identity. Its values
were not relabeled as verified MNQ data. The stricter M6 identified-trade research
path was not bypassed or weakened; this run uses the separate existing candle
backtester, with its approximations explicitly retained.

## Dataset and reproducibility

- Source: `MNQ-Pilot/data/history/fbde3df404083c11.csv`, 11,291 rows.
- Source SHA256: `0f813c32933d97151d5df552cc8c9334aff964fd4d5fe462049b3ec224cb780e`.
- Selected New York calendar dates: September 1, 2, 3, 4, 8, 9 and 10, 2026.
- Selected data: 7,109 one-minute OHLCV rows; September 1 10:57 UTC through
  September 11 03:59 UTC (September 10 local evening).
- Selected CSV SHA256: `a6021eae323837cc9d0465bd98377d0e6879902997060881fb3b098d5d1d4816`.
- September 7 excluded conservatively because holiday treatment is unverified.
- Later dates excluded from this comparison. No untouched holdout is claimed:
  the cache has already been used by earlier adaptive research.
- No interpolation or replacement of missing bars. The September 2 and 4
  09:30–11:30 ET windows each contain 119 of 120 expected minute timestamps.
- Each run records 1,054 gap resets across all selected data, including sparse
  intervals, overnight/weekend boundaries and excluded dates. This is not a count
  of 1,054 missing active-session intervals. No trade was marked gap-affected.

Private local artifacts are in `reports/first-baseline-20261004T014200Z/`:
`plan.json`, `development-bars.csv`, `dataset.json`, `coverage.json`, the three
model result JSON files and `summary.json`. The plan was written before model
results and includes configuration and source-code hashes. The local driver is
`reports/run-first-baseline.py`; it calls shared `run_backtest` with
`paper_config(cfg, 'ny', 'scalp')`, `profile='baseline'`, and one fresh in-memory
journal per model. Artifacts and the driver are ignored by Git and must be
preserved locally for exact reruns. Source bytes were checked unchanged afterward.

## Results

| Existing model | Trades | Net P&L | Win rate | Net expectancy/trade | Profit factor | Sampled equity drawdown |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| EMA pullback | 12 | -$46.50 | 33.3% | -$3.88 | 0.836 | $171.50 |
| Range breakout | 6 | -$15.00 | 33.3% | -$2.50 | 0.908 | $141.00 |
| VWAP reclaim | 9 | -$223.00 | 11.1% | -$24.78 | 0.277 | $255.00 |

Each model had zero $150+ net winning days. An additional two ticks of adverse
cost on each side produces net totals of -$80.50, -$33.00 and -$253.00 respectively.
This is a cost sensitivity calculation, not a rerun with different fills.
Independent model runs can overlap; their P&L must not be summed as a portfolio.
The sample is too small and uncertain to promote a model or conclude that one
has a durable advantage. No Monte Carlo or pass-probability estimate is warranted.

Execution assumptions remain the existing candle model: next-bar-open entries,
stop-first handling of ambiguous stop/target bars, configured costs, HLC3-based
bar VWAP, and no inferred trade delta. No ambiguous exit was flagged in these
runs. Drawdown is sampled at candle resolution, not a verified intrabar maximum.
Configured commission is $1.50 per contract round trip and slippage is two ticks;
the baseline scalp target is 1.8R. Existing sizing and account limits were kept.
This is not the newly requested dated $50K Combine-to-payout account model.

## Other available data and remaining gate

Read-only inspection found 735,026 legacy prints in `shadow-independent.sqlite`
with zero provenance rows and 14,032 in `shadow.sqlite` without a provenance
table. They cannot establish contract-identified research evidence. The inspected
preserved replay captures had no usable historical bars or trade prints.
Existing databases and backups were not changed.

Next: acquire and audit a contract-identified historical dataset, record provider,
contract/roll treatment, timestamps, coverage and costs, then freeze chronological
development/validation/holdout boundaries before strategy search. The official
TradingView MCP connection is authorized locally but its tools are not loaded in
this chat; a fresh Codex session must verify its actual symbol/bar capabilities.
Do not assume that MCP supplies sufficient history or trade-print fidelity.

Before prop-firm outcomes are modeled, freeze the applicable dated Topstep $50K
Combine and Express Funded Standard rules and implement/test the separate account
path, including drawdown, consistency, qualifying days and payout effects. The
requested five $150+ winning-day target alone is not a complete payout model.
Strategy search and model promotion remain separate from production activation.

## Verification and changes

Windows targeted backtest/research/recording discovery: **37 passed, 0 failed,
0 errored, 0 skipped**. No full-suite rerun was necessary for this experiment-only
checkpoint; macOS was not run. No application source, configuration, strategy,
risk or order behavior changed. No provider login, order test or live trading
occurred. Raw research files remain local and excluded from publication.

Tracked changes: this report, `SESSION-HANDOFF.md`, and `MIGRATION_ROADMAP.md`.
Publish only these documentation changes on the report branch; no merge.

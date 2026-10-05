# Identified MNQ history: frozen-candidate evaluation

Completed October 4, 2026 HST (October 5 UTC). Code checkpoint `bc9214c`;
results branch `codex/identified-history-validation`.

## Acquisition and integrity

The user authorized additional historical data acquisition and a new backtest.
The paused masked login was reopened and authentication succeeded locally.
The history-only wrapper reused existing `ProjectX.select_mnq` and `download_bars`.
Its only permitted data routes were `Contract/available` and
`History/retrieveBars`, plus internal authentication. No account query, broker
order permission, stream subscription or runtime-database mutation was needed.
Credentials remained in memory and the acquisition process exited on completion.

- Provider: ProjectX/TopstepX.
- Contract: **MNQZ6 / `CON.F.US.MNQ.Z26`**, validated $0.50 tick value and 0.25-point tick size.
- Requested: July 6 through October 3, 2026, end exclusive, UTC (89 days).
- Returned: **45,652 one-minute OHLCV bars**, August 6 00:26 UTC through October 2 20:59 UTC.
- SHA256: `146969da25e4e56ec18be4bd37bb59dd552989c69fe9afd026f9577f0ed7e3c5`.
- Output directory: `reports/identified-history-20261005T002509Z/`.
- Data file: `bars.csv`; companion files: `acquisition-plan.json`, `contract.json`,
  `dataset.json`, `coverage.json`, and `COMPLETE.json`.

One explicit contract was requested throughout; there was no stitching or local
back adjustment. Historical candles are not trade prints, bid/ask observations,
or depth data. The returned file passed the shared chronological, OHLC, volume
and tick-alignment checks. Its hash and the research source hashes matched after
evaluation. This establishes provider-response provenance, not independent
exchange verification of every price or a guarantee of all-history completeness.

The full file has 5,874 observed timestamp gaps, including closures and sparse
earlier trading. No complete 09:30–15:55 ET session exists in its August portion.
Downloading an active December contract therefore did not obtain 89 complete
front-month trading days. Older raw bars are preserved but were not forced into
the primary evaluation or represented as continuous-contract history.

## Frozen method and data gate

All **18 previously selected configurations** were frozen before acquisition
using the prior shortlist and its hash. No parameter changes, new grid search,
winner reselection, portfolio combination or production activation occurred.
The primary interval was September 16–October 2 inclusive in New York time,
excluding all previously searched dates through September 15.

Before any P&L was calculated, the separate coverage audit required a verified
calendar session and every minute from 09:30 through 15:55 ET, inclusive (386
timestamps). No missing bars were filled. Eligibility yielded **12 sessions /
4,632 bars**: September 16, 17, 21–25, 28–30 and October 1–2.
September 18 was excluded because the existing calendar marks its expiry schedule
unverified; September 19–20 and 26–27 are weekends. None of the other weekdays
failed the coverage gate. The calendar was not weakened to include the expiry date.

Each candidate ran with the existing separate-account paper rules, then again
with two additional slippage ticks. Shared entry, sizing, risk and OHLC fill
mechanics were unchanged. Any unresolved position across a gap or partition end
would censor that run; **none of these 36 runs was censored or failed**.
Both candidate IDs and eligible dates were recorded before evaluation outcomes.

Outputs bind the provider, contract and input hash at each result's envelope.
The legacy research signal's internal `provenance_status` remains `unknown`:
this experiment does not claim a new per-event provenance interface. Use the
verified input envelope and file hash for this offline attribution. No M6
trade-print provenance rules were relaxed.

## All candidate results

Net results include configured costs. Higher-slippage results are complete
resimulations: risk sizing or entry rejection can change trade counts. Each row
is an independent account experiment, not a component of a summed portfolio.

| Candidate ID | Family | Base trades | Base net | Higher-slippage net |
| --- | --- | ---: | ---: | ---: |
| `6fbe7fb9744c21bb56e9` | Opening breakout | 3 | $45.50 | -$37.50 |
| `1d5032fffe280b0cb9f9` | Opening breakout | 3 | $45.50 | -$37.50 |
| `d4ebbad2f7dd3b7d868a` | Opening breakout | 3 | $45.00 | -$37.50 |
| `fbd3b32f7d0be25287d7` | Opening reversal | 2 | $216.00 | $214.00 |
| `338409a9ef0bba1df19f` | Opening reversal | 2 | $179.00 | $177.00 |
| `74aede7276d81a6189b0` | Opening reversal | 2 | $142.00 | $140.00 |
| `5d2e460d5da92f815151` | Channel breakout | 28 | -$252.00 | -$15.00 |
| `b7bb337da979cb0072d5` | Channel breakout | 11 | $23.00 | -$43.50 |
| `1e03e87c9d9aacd905ce` | Channel breakout | 10 | $197.50 | $23.00 |
| `a91badb824c239379ac7` | EMA pullback | 23 | -$369.00 | -$469.50 |
| `c400f70b8d0b6ec208ae` | EMA pullback | 20 | -$553.50 | -$416.50 |
| `96a74d4cabcaf2e5dd5b` | EMA pullback | 16 | -$396.50 | -$372.00 |
| `3086ab6e0108fefed67b` | VWAP reversion | 27 | -$568.00 | -$599.00 |
| `c3ba215317820ac31447` | VWAP reversion | 27 | -$195.50 | -$17.00 |
| `05fb184db2ad14422a24` | VWAP reversion | 21 | -$15.00 | -$38.50 |
| `6cf4182c3339b17a0f6a` | Band reversion, 3R | 18 | $318.50 | $203.50 |
| `d88b167f7c26dd6791e6` | Band reversion, 2R | 18 | $448.00 | $234.50 |
| `cb7c153a766c62a6e1f9` | Band reversion, 2.5R | 18 | $414.50 | $257.50 |

Eleven of eighteen were positive at baseline; seven stayed positive under higher
slippage. The opening-reversal results contain just two trades per configuration,
too few to infer reliability. Related variants are dependent evidence.

The band-reversion family is worth further predeclared testing. Its three frozen
variants share short-only direction, a ten-bar mean/deviation window, 0.25 buffer
(1.75 standard deviations total), and a 0.5 ATR stop. Their only difference is
target R. The 2R variant recorded 61.1% wins, $24.89 net expectancy, 2.939 profit
factor and $75 sampled drawdown over 18 trades. Under higher slippage it had 14
trades, $16.75 expectancy and 2.278 profit factor. These are descriptive outcomes,
not grounds for selecting the new observed winner for deployment.

The earlier promising EMA10/20 long-only candidate lost $369 in this larger
period. That weakens the earlier hypothesis and is preserved rather than hidden.
Band reversion itself lost money in the earlier three-day comparison; its newer
positive result does not erase that contrary evidence.

No candidate reached five $150+ net winning days in this 12-session baseline:
the highest count was two (band reversion 2.5R). Under higher slippage, every
candidate had zero such days. This is a descriptive legacy metric, not a dated
Topstep challenge/payout simulation or a claim about eventual qualification.

## Limits and next decision

This is a later-period frozen-candidate test, not an untouched final holdout:
prior human/provider-data exposure cannot be fully audited. Twelve sessions are
still below the previously recorded confirmation support floor. No candidate
passes promotion. No alpha significance, Monte Carlo success probability or
profitable combined portfolio is inferred from these dependent experiments.

OHLC execution retains stop-first ambiguous exits and configured fills; actual
spread, queue position, within-bar path, MAE/MFE ordering and intrabar drawdown
are not established. The existing paper account model is not the requested
dated $50K Combine/Express Funded simulator. macOS was not run for this task.

Next recommended work: acquire additional liquid, contract-identified historical
periods across contract expiries with explicit roll treatment, and prospectively
freeze further evaluation dates. Preserve all 18 outcomes; do not optimize the
band-reversion targets on these twelve sessions. Dated prop-account modeling and
Practice certification remain separate unfinished gates. Astra Medium is
recommended for this data and evaluation work.

## Verification and preservation

Targeted Windows backtest, M6 research, recording and strategy-search suite:
**48 passed, 0 failed, 0 errored, 0 skipped**. No application source/configuration
changed, so the full 728-test suite from `bc9214c` was not redundantly rerun.

Private local helpers: `reports/download-identified-history.py` and
`reports/evaluate-identified-history.py`. Results are under the acquisition
directory's `frozen-candidate-evaluation/`, including coverage audit, evaluation
plan, all baseline/stress files and summary. Preserve these ignored artifacts
locally; Git only checkpoints this report, the handoff and the roadmap.
The earlier paused acquisition folder and every previous research artifact remain.
Existing runtime databases, backups, strategy/risk/order rules and live settings
were not changed. No orders, merges or raw-data publication occurred.

# MNQ Pilot — first backtest review

The combined strategy lost money. The most useful next step is to correct the session comparison and test entry and exit changes independently. No new variant has yet been evaluated on the underlying August prices.

## Evidence reviewed

- Export: `MNQ-backtest-a3424511f18e4c7a8bb9082d06b38bb0.json`, build 0.4.0.
- Contract: MNQU6 (`CON.F.US.MNQ.U26`).
- Dataset: 29,100 one-minute candles, August 2, 2026 at 22:00 UTC through August 31 at 23:59 UTC. Requested interval was August 1–September 1 UTC.
- Session: all available hours. Maximum 10 trades and two losing trades per futures trading day. $50 scalp risk ceiling, $1.50 round-trip commission per contract, two ticks slippage per side.
- 69 closed trades; no trained candidate filter. Scores were fixed values of 0.70, 0.72 and 0.74, not learned win probabilities.
- The export contains trades and decisions, but not the raw candles. Alternative outcomes cannot be reconstructed from it.

## Win rate and actual reward/loss

| Measure | Observed result |
|---|---:|
| Winners / losers / flat | 25 / 44 / 0 |
| Win rate | 36.23% |
| Average net winner | $29.22 |
| Average net loser, magnitude | $19.86 |
| Realized payoff: average net winner / average net loser | 1.47:1 |
| Break-even win rate at that payoff | 40.47% |
| Required payoff at observed win rate | More than 1.76:1 for positive expectancy |
| Gross P&L, after modeled fills/slippage but before commissions | $36.50 |
| Commissions | $180.00 |
| Net P&L | −$143.50 |
| Net expectancy per trade | −$2.08 |
| Mean net R, net divided by each trade's planned all-in risk | −0.059R |
| Profit factor | 0.836 |
| Bar-close sampled drawdown | $229.50 |
| Net with two extra ticks at both entry and exit | −$383.50 |

For this sample, `expectancy = 0.3623 × $29.22 − 0.6377 × $19.86 = −$2.08`.
The break-even equation is `p = average_loss / (average_win + average_loss)`.
At a 50% win rate and the same average winner/loser, expectancy would be about $4.68 per trade. That is a hypothetical, not a forecast: changing targets or filters can change both win rate and payoff.

The average planned gross target/stop multiple was 1.79. This is not the realized 1.47 payoff. Fees, varying position sizes and early exits explain why those measures differ; neither should be substituted for the other. R-multiples normalize each result to its own planned risk.

The nominal 95% Wilson interval for win rate is 25.90%–48.02%, under an independent-trade assumption. Trades cluster within days, so that assumption is optimistic. A separate exploratory bootstrap resampling the 22 observed trade days gives an expectancy interval of approximately −$7.30 to +$2.60 per trade. It assumes exchangeable day blocks and includes the partial final trading day; it is not a future-performance interval. This sample does not establish an edge.

## Which setups contributed?

| Strategy | Trades | Win rate | Avg net win | Avg net loss | Realized payoff | Net | Profit factor | Extra-cost net |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| EMA pullback | 20 | 35.0% | $45.29 | $21.08 | 2.15:1 | +$43.00 | 1.157 | −$43.00 |
| Range breakout | 48 | 35.4% | $18.59 | $19.35 | 0.96:1 | −$284.00 | 0.527 | −$428.00 |
| VWAP reclaim | 1 | 100% | $97.50 | — | — | +$97.50 | — | +$87.50 |

EMA is the first candidate worth studying separately, not a validated winner. Its largest winner was $64; removing that one trade leaves −$21. The subgroup also loses under the extra-cost stress test.

Breakouts contributed the largest loss. Their winners were smaller than their losers despite the nominal 1.8R target. Of the 48 breakouts, 35 timed out, 10 stopped out and only three hit the target. The baseline accepts a six-bar break with EMA alignment, body strength and relative volume, but does not require trend agreement with VWAP, meaningful trend efficiency, or a strong close near the extreme. Those are concrete entry-quality hypotheses to test.

One reclaim trade is insufficient to judge that model. Its $97.50 profit came from a time exit, not a target fill. Its planned target was 7.2 times the stop distance: the VWAP target can be much farther away than the continuation models' fixed multiple. A large intended target does not prove an achievable scalp payoff.

These are subgroups of one combined-account test. Disabling breakouts would change which EMA/reclaim trades become eligible and when daily limits trigger. Adding the remaining historical profits is not an EMA-only backtest.

## Session coverage is the largest design issue

| Entry hour, New York time | Trades |
|---|---:|
| 18:00–18:59 | 49 |
| 19:00–19:59 | 17 |
| 20:00–20:59 | 3 |
| Other hours | 0 |

All entries occurred in the early evening. There were 4,343 decisions blocked as “Daily entry limit reached.” With all-hours trading and a two-loss stop, losses early in the futures day exhausted the entry allowance before London or New York. This report cannot tell us whether the strategies work during the New York window you intended to trade.

Keep the risk limits. Run New York, London and Asia separately with identical costs. Do not raise the loss allowance to manufacture more funded-account trades. The update defaults new backtest selections to New York and makes block reasons specific. Existing live settings are not changed.

## Exit behavior

| Exit | Trades | Net contribution |
|---|---:|---:|
| Three-minute time exit | 46 | +$75.50 |
| Stop loss | 16 | −$597.50 |
| Profit target | 7 | +$378.50 |

Two-thirds of trades timed out. This suggests the holding period and target reachability deserve testing, but does **not** prove a longer hold would help. Time exits were positive in aggregate and may have prevented further losses. Only the original prices can reveal the tradeoff.

The extra-cost column is a fixed-trade sensitivity calculation. It does not rerun fills, trade eligibility, position sizing or daily lockouts. For stronger validation, repeat the backtest with slippage set from two to four ticks per side.

## What build 0.5 adds

Four fixed research profiles form a small, explicit comparison:

| Profile | Entry rules | Time exit |
|---|---|---:|
| Baseline | Original scalp rules | 3 minutes |
| Baseline entries / longer hold | Same entries | 6 minutes |
| Quality filters | Additional setup filters | 3 minutes |
| Quality filters / longer hold | Additional setup filters | 6 minutes |

Targets and structural-stop rules stay the same across these experiments. Longer-held positions can change later eligible entries, so the comparison replays the entire strategy rather than editing historical P&L.

For all quality profiles, the signal must close in the directional top 30% of its bar and its structural stop must not exceed 1.5 ATR. EMA/breakout entries additionally need:

- Price on the trade side of VWAP, with VWAP slope not opposing the trade.
- Ten-bar directional efficiency of at least 0.30: absolute net displacement divided by total absolute close-to-close movement, using up to ten changes during startup.
- Previous EMA separation and two-bar fast-EMA change of at least 0.15 ATR in the trade direction.
- Entry within 2.5 ATR of VWAP.
- Relative volume of at least 0.8 for pullbacks and 1.5 for breakouts, against the previous six bars.

Reclaim quality profiles instead require directional efficiency no greater than 0.35, in addition to the original flat-VWAP, displacement and sweep/reclaim rules.

These are deliberately limited research hypotheses, chosen after reviewing this August report. They have not been optimized against the candles. They might reject too many setups or perform worse. All qualify/reject reasons and the new setup measurements are recorded, and each result includes the profile, settings and an engine source hash. No profile is promoted to live trading.

The dashboard now includes realized payoff, break-even win rate, net R, entry hours, and strategy/exit breakdowns. It also exports the underlying dataset CSV. Mac launches now use the terminal credential prompt that you confirmed works.

## Next evaluation

1. Export the saved August dataset using **Export dataset CSV**. This is required to rerun the experiments here. It should match dataset SHA-256 `a49ad2dfe5f23753bee0e76d10c20815af9cbb50d60f58f81184aa74daf49085`.
2. First run **EMA pullback / New York / Compare all 4 profiles**, retaining the same fees, slippage and risk limits. Then independently evaluate breakouts and reclaim. Do not combine models until their individual behavior is understood.
3. Treat all August results as development evidence. We have already inspected this month. Reserve later, unexamined data for validation, and keep the selected rules fixed before looking at those results.
4. Evaluate net expectancy, realized payoff, drawdown, losing streaks, result concentration and full-replay cost stress. Win rate alone is not the selection objective. Require positive net expectancy after costs, performance across multiple periods, and no dependence on one or two large winners before considering promotion. There is no universal trade count that proves profitability.
5. Repeat on later chronological windows. If a later window motivates a rule change, that window becomes development data; the revised rules need another untouched interval. Record all attempted variants, including failures. Replaying the same prices does not create new evidence.
6. For actual machine learning, the existing training path requires at least 200 eligible tick-replay trades across 20 dates and chronological training/validation/test partitions. That is only a minimum engineering gate, not proof of reliability. Candle fills remain approximate and cannot reconstruct footprint evidence. Research-profile trades are currently excluded from the existing baseline candidate-training action so incompatible feature/outcome policies are not mixed.

Testing many alternatives and selecting their best historical result can overfit. See Bailey and coauthors, [Online tools for demonstration of backtest overfitting](https://www.davidhbailey.com/dhbpapers/overfit-tools.pdf). The update records the count of experiments in each run; retain all runs to track the full search history.

## Reproduce this analysis

From the app folder, with the original exported report available:

```bash
python -m pilot.analyze_report /path/to/MNQ-backtest-a3424511f18e4c7a8bb9082d06b38bb0.json --output review
```

On Mac, use `.venv-macos/bin/python` in place of `python`. The included `first-backtest/trade-diagnostics.json` contains the recomputed metrics, source report hash, dataset identity and deterministic bootstrap settings. No data download or trading connection is needed for this analysis.

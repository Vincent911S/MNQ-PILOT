# MNQ Pilot 0.3.0 research specification

## What caused the missing trades?

The 0.2 implementation silently returned no plan when its continuation exit
template could not be satisfied: at least two contracts, an even quantity,
a $400 whole-position TP1, and an observed structural level beyond TP1.
The user screenshot proves that signals and data halts occurred, but does
not reveal the `accepted` field. Without their local journal we cannot say
which exact gate rejected each historical signal. The code confirms these
are possible blockers. Passive limits also required a trade through within
30 seconds. Stale data permanently disarmed the old paper engine.

The original continuation exit policy is preserved. Scalps use a separate
exit policy that avoids the runner-level prerequisite and permits one
contract. Decisions now distinguish planning rejections from missed fills,
daily limits, unavailable data, and user pauses.

## Research basis and limits of the evidence

CME explains the use of moving averages and prior highs/lows as possible
support/resistance zones, including pullbacks and breaks. This supports
testing these model families; it does not establish profitable entry
thresholds or returns. The EMA lengths and numerical filters below are our
predeclared research choices, not rules validated by CME. [CME: Support and
Resistance](https://www.cmegroup.com/education/courses/technical-analysis/support-and-resistance)

Cont, Kukanov and Stoikov find a relationship between short-interval price
changes and order-book flow imbalance in a sample of 50 US stocks. That is
evidence about price formation, not a demonstrated net MNQ trading strategy.
The bot receives trade prints, not a reconstructed order book; trade delta
must not be called the paper's order-flow imbalance. [Original research:
The Price Impact of Order Book Events](https://arxiv.org/abs/1011.6402)

ProjectX documents trade price, volume, timestamp and buy/sell type in
`GatewayTrade`. It separately documents quotes and depth. We use its trade
classification when supplied, leaving unknown classifications unknown.
No footprint, quote spread or depth is fabricated from candles. [ProjectX
real-time payloads](https://gateway.docs.projectx.com/docs/realtime/)

No reliable source reviewed establishes that these exact rules are
profitable on MNQ after the user's fees/slippage in Asia, London or New York.
Mean reversion toward a locally observed VWAP is an explicit hypothesis.
This release is for collecting evidence and identifying failed hypotheses.

## Common definitions

- Only completed one-minute bars inform entries. At least 10 closed bars
  and 3 closed-bar VWAP observations are required.
- ATR: existing mean true range over up to 15 completed bars, minimum 0.5
  points. Scalp signals require ATR >= 2 points.
- Body fraction: (close - open) / max(high - low, 0.25).
- Relative volume: last completed bar volume / mean volume of the prior 6.
- Classified coverage: classified trade volume / total bar volume.
- When coverage >= 90%, directionally opposing delta below -35% vetoes an
  entry. Unknown-side prints do not masquerade as buying/selling pressure.
- Stop: extreme of the last two completed bars plus 0.5 points away from
  the entry. Require a distance from 2 points through 2.5 ATR.
- Scores are fixed rule scores (0.70, 0.74, 0.72), not probabilities. They
  never increase scalp risk. The existing minimum score filter still applies.

## Entry models (short side mirrors long)

| Model | Long entry conditions | Target |
|---|---|---|
| EMA pullback scalp | Prior EMA(5) > EMA(9) by >0.08 ATR; prior fast EMA rising by >0.08 ATR over two bars; latest low touches prior fast EMA +0.15 ATR; close back above current closed-bar EMA(5); body >=0.25; close no more than 1 ATR from fast EMA; relative volume >=0.6 | 1.8 times initial stop distance, rounded toward entry |
| Range breakout scalp | Close crosses the prior six-bar high by 0.25 points to 0.75 ATR; prior range <=3.5 ATR; body >=0.45; relative volume >=1.15; fast EMA above slow EMA | 1.8 times initial stop distance, rounded toward entry |
| VWAP reclaim scalp | Absolute two-sample VWAP slope <=0.08 ATR; previous close >=0.7 ATR below VWAP; latest low sweeps six-bar low, then closes >0.25 points back inside; positive body >=0.25 | Last completed-bar observed VWAP, rounded toward entry |

No current/forming-bar OHLC is used. The original continuation strategy's
live profile is not an input to the new scalp models. Mixed mode selects by
rule score, logs every detected candidate, and shares one position budget.
These candidates are consequently not statistically independent.

## Execution and costs

Budget is min($50, configured base risk, configured maximum, remaining bot
daily room, remaining platform daily room less reserve, account cushion less
reserve). Quantity rounds down and may be one. Stops are not tightened to
force a quantity. The reserve includes commission and two-sided configured
slippage. This is conservative relative to an exit limit filling at target.

Signals queue a next-print simulated entry. The fill must have a strictly
later timestamp, within five seconds, with the stop still valid. Proposed
fill is the trade price plus adverse configured slippage. Cancel if adverse
movement from the signal exceeds max(1 point, 0.5 ATR). Recompute quantity
and net reward/risk at this proposed fill with the target and structural stop
unchanged. Require net reward/risk >=1 after estimated costs. Even then,
profitability depends on win probability and realized execution.

The whole scalp closes at its limit target, structural stop, three-minute
time exit, session flatten or risk exit. Targets require trade-through, not
merely touch. Time exits use the next received print; absent data, a timed
exit cannot be promised. Stops/time exits charge adverse slippage. Limits
do not model queue position or partial fills; market entries do not use a
measured bid/ask spread. These are material approximations for scalping.

The original policy of closing half at $400 position gross then managing
runners is unchanged in continuation mode. All modes retain daily risk and
profitable-day stops. A zero-trade session remains possible.

## Evaluation workflow

1. Replay the existing recorded ticks in both modes with the same session,
   calendar, risk settings, fees and slippage. These old periods are now
   development data. Never call repeated replay additional samples.
2. Collect new untouched sessions across different market conditions, with
   no rule adjustments based on those holdout results. Compare strategies
   separately by session and version. Report sample sizes and gap exclusions.
3. Inspect average net P&L, profit factor, drawdown, losing streaks, trade
   duration, fill rate and gate frequencies. Exported trade fills and signal
   decisions support further analysis. The dashboard shows count, win rate,
   mean net, net, profit factor and a cost-stress result.
4. The stress column deducts two extra ticks at both entry and exit for every
   contract. A positive paper result that disappears under plausible costs
   is not robust evidence. Profit factor is blank when no losses exist.
5. Trades tagged with known feed gaps are excluded from summary/training,
   but remain in the journal. Historical CSVs lack sequence IDs and a gap
   sidecar; not all missing intervals can be reconstructed. VWAP is calculated
   over the observed segment, not guaranteed to match a full-session chart.
6. The existing candidate trainer is exploratory, uses filled trades only,
   and does not activate a model. Scalp/continuation and session mixtures can
   confound a pooled classifier; use homogeneous datasets for inference.
   Decisions do not yet have counterfactual outcomes or learning labels.

Raw ticks are retained in `data/shadow.sqlite`. Decision history is stored
in its new `decisions` table. Existing account and trade tables are preserved.
Exports include settings, strategy identifiers, all decisions, trades and
recent events. Replays use a new database and do not alter the live paper
account. News blackouts and holiday calendars remain manually configured.

## Verification

89 automated tests passed on the Linux runtime, including long/short model
fixtures, causality of completed-bar inputs, full synthetic print streaming,
fill-time sizing, fees, target/stop/time exits, data recovery, persisted paper
settings and existing Practice-account protections. A predefined synthetic
stream produced two scalp trades and zero original-continuation trades. This
is an engineering regression check, not a backtest or profitability result.
Windows launch and authenticated TopstepX streaming need local verification.

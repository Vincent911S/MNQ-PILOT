# Core momentum baseline - October 25, 2026

## Scope

User approved replacing the infrequent Core engineering baseline with momentum.
`core-momentum-v1` is a separate shadow-only strategy. Existing combined strategies,
Practice policies, prior runs and broker behavior remain unchanged. No model,
depth inference, gamma feed or internet call is required in the decision path.

## Frozen rule

- One evaluation per newly completed one-minute candle; both directions.
- Require 16 contiguous observed completed same-session candles. Exclude the
  incomplete first recording minute. Historical/catch-up rows cannot enter live.
- Three-candle close movement must be at least max(0.25 points, 0.25 * shared ATR).
  Positive movement proposes long; negative movement proposes short.
- Reuse Market.atr, not a second indicator implementation. Stop is 1.5 ATR rounded
  up to MNQ ticks, target 2.5R rounded down. Reference is the fresh observed trade.
- Existing two-second evidence checks and shared quote-gap policy remain intact.
- Native account retains 5-10 MNQ, $250 planned risk, $1,000 daily loss, three
  attempts, two losses, $1,500 objective, $200 reserve, two-hour entry window,
  15-second entry expiry and 10-minute maximum hold. Skip if sizing cannot fit.

These are frozen engineering assumptions, not optimized parameters or a claim of
edge. More candidate evaluations do not expand the account budget.

## Research basis and limits

[AQR time-series momentum](https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum)
supports investigating the broad strategy family; its evidence does not validate
this minute-scale MNQ rule. [CME gamma explanation](https://www.cmegroup.com/education/courses/option-greeks/options-gamma-the-greeks)
describes option delta sensitivity. Futures prints cannot supply dealer gamma;
options exposure would require separately sourced data and explicit assumptions.
Gamma is deferred rather than fabricated or made a Core startup dependency.

## Operation and evidence

Use the optional native environment from MNQ-Pilot:

    .venv-learned/Scripts/python.exe -B -m pilot.core_shadow --replay --capture reports/orderflow/<capture-id>
    .venv-learned/Scripts/python.exe -B -m pilot.core_shadow --live --capture reports/orderflow/<active-capture-id>

Select the exact source explicitly. Replay requires an audited finalized capture;
live requires an active market-only source. Live uses one owner and rejects prior
same-session Core/combined experiments instead of silently granting a new budget.
There is no automatic restart. Core source identity cannot switch. Read waits,
run duration and decision count are bounded. Plans retain policy, code hashes and
source-plan hash; decisions retain availability and prefix hashes. Final reports
retain unresolved/censored positions before closing simulator resources.

Outputs are local ignored reports/core-shadow/<run-id>/{plan,status,FINAL}.json
and decisions.jsonl. orders_enabled and practice_activation_allowed stay false.

## Validation performed

Full Windows suite initially: 1,254 passed, 0 failed, 0 errored, 25 skipped.
After adding two preservation tests: targeted native Core suite 10 passed,
0 failed/errored/skipped. Existing native combined regression suite: 96 passed,
0 failed/errored/skipped. Full final suite result is recorded in the handoff.
macOS was not tested here.

Preserved source orderflow-20261020T235005Z-93091bcc produced offline result
core-20261026T015609Z-1e2b527a: 30 decisions, one entry, one closed trade,
zero open orders/positions, no censoring, simulated net +$526.40 after $6.10 fees.
Entry BUY 5 at 29884.50; target exit 29937.75. The stop was canceled by OCO.
This is retrospective recomputation, NOT independent forward validation.
The native model assumes L1 displayed size and does not establish queue position,
partial-fill realism, broker fills or profitability. Original recording untouched.

## Remaining Core acceptance

A fresh uncensored forward lifecycle is still required, including return to
scanning. Finish/audit the current collector separately. Complete Core operations
view and controlled failure/recovery acceptance, then implement/review a separately
armed Practice route for this exact policy. Existing combined manifests cannot
arm Core. Supervised broker reconciliation and local approval remain mandatory.
Core is not yet fully accepted and no broker orders were enabled.

Final Windows suite including Core desk: 1,258 passed / 0 failed / 0 errored / 25 skipped (1,283 total).
Core native tests: 10 passed; existing combined native regression: 96 passed.
macOS remains untested. Trading/broker behavior and account limits unchanged.

## Read-only Core desk

Open MNQ-Pilot/Open-Core-Desk.cmd, then http://127.0.0.1:18773/ on this PC.
It runs independently of AI research and broker sessions, reads retained Core
status every two seconds and explicitly separates offline/live modes. Run selection
preserves access to prior evidence; it never pools independent simulated accounts
into a broker balance. Signals, position/order counts, closed net, attempts/losses,
protection and fill records are shown. Missing/stale evidence remains explicit.
This is the initial Core operations view; broker-ledger integration and fresh
forward lifecycle verification remain pending. The existing Practice desk remains
unchanged. No launcher can arm Core orders.

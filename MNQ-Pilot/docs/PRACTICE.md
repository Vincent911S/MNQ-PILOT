# Practice integration — experimental

Start with the paper dashboard and real-data shadow recording. This runner is for **Topstep Practice accounts only**. A simulated flag alone does not distinguish XFA from Practice; the adapter also requires an explicit account ID, an active tradeable account, a Practice name, and a local enable flag. XFA, Express, Combine, Funded and Live names are rejected.

## Before launching

1. Use a fresh, empty Practice account with **no trades in the current trading day**. Reserve it exclusively for this runner; do not use manual orders, copy traders or another bot in that account.
2. Enable **Auto OCO Brackets** in TopstepX Settings → Risk Settings. Position Brackets mode rejects the API's attached bracket fields.
3. Verify the active MNQ contract and actual commission. Set contract limits in config.json to those applicable to your Practice profile.
4. Review the session's economic releases, holidays and early closes. Populate the calendar fields. This is a local integration test, so do the first runs while awake and able to inspect the platform.
5. Close other Pilot instances. Run **Start-Practice.cmd**, enter credentials locally, the Practice ID, and your reviewed session date. The launcher waits until 09:20 New York time if started earlier and requests that Windows remain awake. It cannot prevent outages, forced updates, manual sleep or a closed terminal.

The first run may generate no entries because prior-session structure is not populated. There is no forced order button. The baseline is allowed to sit out.

## Behavior

- Reads live trade prints and generates signals from completed one-minute bars.
- Polls the account and native orders approximately once per second. This is not HFT, queue scalping or a low-latency execution system.
- Submits a separate limit-entry/native OCO bracket for each target allocation. Initial brackets accompany every entry leg. It never retries an uncertain placement.
- Requires every parent entry to fill. If a basket is uneven/partially filled for more than three seconds, it requests cancellation and flattening. This conservative abort is not full partial-fill optimization.
- Confirms protective stop quantity against the actual open position before proceeding.
- Detects completed native profit-taking exits; after at least half the original position exits profitably, moves all remaining stops to cost-adjusted breakeven or an ATR trail, whichever is tighter.
- The native target tick offsets use the planned entry. Price improvement or differing partial entry prices can make actual TP1 gross differ slightly from $400. Practice validation must measure this before XFA support.
- Stops taking new baskets once actual account net profit is at least $150, or configured trade/loss limits are reached. Existing runners continue.
- The Practice runner stops at a conservative **$300 intraday loss trigger** with default settings (`$400 bot stop − $100 execution reserve`). Its initial Practice loss floor is starting balance minus $2,000. It runs for one trading session and does not maintain a multi-day XFA trailing floor.
- A disconnect or stale feed halts the session; it requests best-effort cancellation/flattening if connected. Broker-native stops remain until flat is confirmed. If a request is uncertain, inspect and reconcile in TopstepX; no unattended restart is attempted.

## Session journal and recovery

`data/practice-session.json` is written before any order transmission and updated through execution. Its presence prevents a fresh run from silently forgetting earlier exposure. After confirming the account is flat and all orders canceled, archive that file under a unique filename before another reviewed Practice session. Never delete it to bypass unresolved exposure.

The local dashboard and Practice runner are separate processes in v0.1. The dashboard does **not** control, flatten, display or confirm actual Practice broker positions. Use the Practice console and TopstepX to monitor those orders. Dashboard buttons affect local paper positions only.

## Calendar configuration example

The following is a schema example, not a real event schedule:

```json
{
  "closed_dates": ["YYYY-MM-DD"],
  "early_closes": {"YYYY-MM-DD": "12:55"},
  "blackouts": [{"start":"YYYY-MM-DDT13:55:00+00:00", "end":"YYYY-MM-DDT14:10:00+00:00"}]
}
```

Replace placeholders with verified dates; do not paste invalid placeholders into config.json. Blackouts block new entries. They do not automatically close an existing runner; use an earlier `flatten_time` for a session if that is your intended policy.

## Account-side acceptance checklist

Before extending the adapter to XFA, verify in Practice:

- Actual endpoint field shapes, trade-side semantics, contract selection and data entitlement.
- Native stop/target creation on every entry and OCO sibling cancellation after each fill.
- Partial entries and partial exits, rejected legs, delayed acknowledgments and duplicate-message handling.
- TP1 realized quantity, break-even modification, short-side symmetry and trailing monotonicity.
- Platform-native bracket survival when the local process loses connectivity.
- Flat confirmation and pending-entry cancellation on shutdown, news/day limits and session end.
- Actual commission, slippage and account P&L reconciliation.

Mock tests in this package do not certify these platform behaviors.

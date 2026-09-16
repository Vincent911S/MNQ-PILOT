# MNQ Pilot 0.7 — historical startup and independent paper trials

## Install on Windows or Mac

1. Pause entries, flatten any paper position, stop the feed, then close its terminal with Ctrl+C.
2. Extract **MNQ-Pilot-v0.7-History-and-Trials-Update.zip** completely.
3. Copy the extracted **pilot** and **dist** folders into your existing MNQ-Pilot folder, replacing matching files. They must be alongside the launchers, not nested inside another pilot folder. Keep **config.json**, **paper-settings.json**, **data**, and the existing Python environment. The update contains no credentials, account configuration or recordings.
4. Windows: run **Connect-Topstep-Data.cmd** from that updated folder. Mac: run **bash Connect-Topstep-Data.command** in Terminal from your existing app folder. Use the working local login flow.
5. Hard-refresh the browser (Ctrl+F5 on Windows, Command+Shift+R on Mac). Both the sidebar and http://127.0.0.1:8765/api/state must show **0.7.0**.
6. Choose **Test now · all available hours** and **Scalp research**, click **Apply session & models**, then **Connect TopstepX data**.
7. Watch **Historical context**. Wait for loading and the history/live handoff to finish, then click **Resume entries**. Automatic research runs when connected even if the main paper account remains paused.

The stale “Expected 0.4.0” message was a dashboard packaging defect. This update includes both matching components and a version-agreement regression test. If the mismatch remains, stop the old Python server, confirm you launched the updated folder, and refresh again. A browser refresh alone cannot replace a running Python process.

## Historical startup

Every real-data connection requests 14 calendar days of completed, one-minute candles for the selected active MNQ contract through your existing ProjectX connection. This normally includes the last trading week and enough dates to identify the previous calendar week. No extra provider is required by this implementation. Provider entitlements and available contract history still determine coverage.

The app buffers incoming live prints while downloading. It finishes the current minute, then joins completed historical candles to subsequent live trades. Prints summarized in those candles are excluded from indicator updates so volume is not counted twice. Expect download time plus up to roughly one minute for this handoff, rather than ten new live bars. This is not instantaneous: if history is missing, the subscription starts too late, or a disconnect occurs during loading, the app falls back to live warmup and shows the failure. Reconnect to retry.

Historical bars warm EMA, ATR and VWAP before live trading. The 14 research variants receive the same startup context. No orders are filled against startup candles and those bars are not classified as historical ticks. Only a contiguous recent tail warms the price indicators. A new VWAP anchor still needs its own observations; unavailable history cannot make the engine ready.

The dashboard displays **previous trading day**, **previous week**, and **week-to-date** POC, VAH and VAL, alongside the trading dates actually present. Profile days start at 18:00 America/New_York; weeks use Monday-through-Friday futures trading dates, so Sunday evening belongs to Monday. These profile periods are separate from the selected VWAP anchor (18:00 ET for Test now/Asia, 08:00 London for London, configured NY anchor for New York).

**Accuracy matters:** the API candles contain OHLC and total volume, not the actual historical volume at each traded price. The historical profile spreads bar volume uniformly across one-point price bins and expands a 70% value area around the highest-volume bin. These are explicitly approximate reference levels, not exact exchange or TradingView profiles. Historical VWAP uses HLC3 × volume and subsequent live updates use trade price × volume; the mixed estimate can differ from chart VWAP. Missing bars, holidays, late contract history, and contract rolls can leave incomplete periods. The table shows available dates, not a certificate of complete coverage. No continuous-contract stitching is performed.

Previous-day and previous-week reference levels feed the existing continuation/retest and runner-level logic. Current-week levels are shown as developing context. Scalp models continue using their defined EMA/range/VWAP rules; this update does not silently add untested profile filters. Footprint confirmation requires classified live trades; candles never invent bid/ask delta or absorption evidence.

Completed startup history is retained as a CSV under **data/history** using a contract-specific filename. You can import that CSV in Backtesting after stopping the feed. Replaying it repeatedly does not create independent observations. A fresh download runs on reconnection; saved history is not assumed current after a gap.

Documented historical endpoint and fields: https://gateway.docs.projectx.com/docs/api-reference/market-data/retrieve-bars/

## Independent trials in Test now

Test now gives every new simulated trade a fresh virtual risk budget. Previous wins/losses, maximum trades per day, maximum losing trades, daily profit/loss limits, and the cumulative account floor do not prevent its next eligible entry or liquidate its position. The aggregate 60-second entry cooldown is also removed in this mode. Cumulative P&L, costs and drawdown are still recorded for analysis.

Per-trade stops, targets, size caps and execution assumptions remain enforced. Scalps retain up to $50 planned all-in risk, subject to your lower configured base/max risk. The main engine has one position slot; each of the 14 research variants has its own position slot. They can test different strategies concurrently, but do not open unlimited overlapping copies of a setup. Trading samples remain correlated; fresh budgets do not make observations statistically independent.

The conservative scheduled closure, weekends, configured blackouts/holidays, stale-data pauses and manual controls still apply. Stale data prevents trustworthy new entries. Test now uses a separate **data/shadow-independent.sqlite** ledger; the earlier **data/shadow.sqlite** account results remain available when selecting an account session. Switching modes requires pausing and flattening. New York, Asia and London modes retain aggregate account limits. This separation also applies to all-hours backtests and all-hours automatic research. Synthetic demo and broker Practice safeguards are unaffected.

Research net P&L is the sum of simulated independent trial outcomes, not a feasible funded-account equity curve. Account-session results must be evaluated separately before judging portfolio suitability.

## Exits and automatic improvement

Scalps have no three- or six-minute liquidation timer in paper execution or backtests. They run to their full stop or target, subject to scheduled closure, manual flatten and end-of-dataset liquidation; account risk exits apply in account modes. Continuation mode retains partial exits and protected runners. Scalp variants use one full-position target; multiple scalp targets are not introduced here.

The automatic researcher continues testing 14 fixed variants: EMA and range breakout each combine original/quality entries with 1.3R, 1.8R or 2.4R gross targets; VWAP reclaim has two entry variants and targets observed VWAP. It evaluates net and cost-stressed outcomes, reserves a later forward trial before promotion, and can demote a deteriorating selection. All-hours variants now continue collecting after aggregate account thresholds, with the same independent-budget policy as the main Test now engine.

This is an adaptive rule selector, not an AI inventing arbitrary strategies or guaranteed profitable changes. It makes no recurring LLM API calls. The separate optional model-training and backtesting tools remain available. No newly profitable model is claimed from software tests or your earlier 69-trade report.

### Selection lifecycle

- **Discovery:** inspect the latest 90 days of clean closed trades. A variant needs at least 100 trades across 20 trading days, profit factor at least 1.2, positive net and positive net after two extra ticks per side, profit after removing its best trade, and maximum closed-trade drawdown no greater than $400. Rank eligible variants by extra-cost net per observed trade day.
- **Forward trial:** freeze one candidate. Only positions opened after selection and closed before the current trading day count. At the first completed-day evaluation with at least 50 new trades across 10 days, evaluate once against the same profitability gates. A candidate with insufficient evidence expires after 60 days. Failed windows cannot be reused until they happen to look profitable: a new discovery cycle starts after the evaluation.
- **Promotion:** a challenger must also exceed the incumbent's net on the same forward interval by 10%, with drawdown no more than 1.25 times the incumbent's plus $50. Without an incumbent, the profitability gates apply. When the main account is flat with no pending entry, the selected strategy/profile becomes the exclusive source of new local paper scalp entries. Risk caps and stops cannot increase.
- **Monitoring:** after promotion, if its latest 20 clean trades cover at least five days and lose under the extra-cost calculation, demote it and return future entries to the original discovery baseline. Existing open positions remain managed under their original stops/targets. This demotion is a monitoring rule, not a guarantee against losses before the threshold.
- **Persistence:** outcomes, separate simulated account states and selection history are saved under data/adaptive. Session, contract, risk/cost settings or registry-version changes use separate histories. Reconnection resumes compatible history. Research positions recovered after a disconnect are flagged as gap-affected and excluded from promotion evidence.

The main paper account is never armed automatically. Click **Resume entries** when you want it trading. Adaptive selection applies only to the **Scalp research** paper strategy mode; original continuation and mixed modes are not automatically redirected. Until a variant passes forward validation, the original no-timer scalp baseline drives the main account. A discovery leader alone cannot control it.

### Operational limits

The app and real feed must remain running on your own computer. Historical startup context warms the live trials; it does not generate completed historical trades or run while the computer is asleep. Backtesting remains available to compare entry/target profiles faster on your downloaded datasets; historical reports are not automatically admitted as live forward evidence. No qualified variant is supplied initially, and small samples will not immediately trigger promotion.

The worker uses a bounded queue. Overload or a feed gap invalidates affected research positions and restarts indicators. The main account does not wait for slow research and falls back to the baseline when research updates are stale. Results use locally simulated fills, not verified broker fills. The cost-stress score deducts additional costs from fixed trades; it is not a full rerun of changed fills and risk locks.

These gates do not prove an edge or eliminate selection bias. Variants are correlated, repeated trials can overfit, and later portfolio results may differ from their independent research accounts. Keep all trial history, inspect net profit, drawdown and realized payoff, and validate further before any broker execution. XFA order transmission remains unavailable. Reference: https://www.davidhbailey.com/dhbpapers/overfit-tools.pdf

## Validation and remaining verification

150 automated tests passed. Coverage includes matching dashboard/server versions, no-timer stop/target execution, loss sequences beyond daily limits, unchanged per-trade sizing after extreme cumulative P&L, account-mode safeguards, separate mode ledgers, historical VWAP arithmetic, weekly/day boundaries, no invented footprint data, history/live overlap removal, startup failure fallback, and shared warmup across all 14 research variants. Existing forward-selection and demotion tests also pass.

JavaScript syntax and dashboard element references are checked. Actual authenticated ProjectX history availability, native Windows/Mac operation and visual browser rendering were not verified in this environment. No real strategy returns were rerun because the original candle CSV was not supplied. XFA order transmission remains unavailable.

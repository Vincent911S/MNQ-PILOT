# MNQ Pilot 0.4 — Mac + Windows, with backtesting

A local MNQ research application. Live prices drive simulated paper trades;
backtests evaluate recorded ticks or historical candles. No XFA orders are
enabled. No trained AI model or profitable strategy is supplied.

## Start on your MacBook

1. Install **Python 3.11 or newer** using the macOS installer from
   [python.org](https://www.python.org/downloads/macos/). Its universal installer
   supports Apple Silicon and Intel Macs. The Python.org distribution also
   supplies the Tk login window.
2. Extract this entire ZIP to a writable folder. Open Terminal, type `cd `,
   drag the extracted **MNQ-Pilot** folder into Terminal, and press Return.
3. To sign in for historical downloads or live paper data, run:

   ```bash
   bash Connect-Topstep-Data.command
   ```

   For offline CSV imports/backtests without an API login, run:

   ```bash
   bash Start-Pilot.command
   ```

The first launch creates `.venv-macos` and installs the two small dependencies.
Subsequent launches reuse it. Your browser opens the local dashboard at
`http://127.0.0.1:8765`. Keep Terminal open; press Control+C to stop the app.
The source launchers are also executable `.command` files. Terminal commands
above avoid relying on Finder's file-association/executable-bit handling.
They do not disable or modify macOS security settings. No administrator
privileges are required.

The data launcher accepts your **TopstepX trading-platform username** and its
API key in a masked local window. Use **Command+V** on Mac. Credentials remain
in memory. Sign-in alone does not start a live feed or place orders.

The Mac launchers use macOS `caffeinate` to prevent idle sleep while the
process runs. Closing the lid, manual sleep, power loss or loss of network can
still interrupt live data. Downloaded/imported datasets work offline.

If Python reports a certificate-verification error, follow the Python.org
installer's **Install Certificates.command** instructions. Never disable TLS
verification. See [Python's macOS instructions](https://docs.python.org/3/using/mac.html).

## Run your first backtest

1. Open **Backtesting** in the sidebar. If a live/demo feed is running, pause
   entries, flatten any paper position, then stop the feed.
2. Choose a data source:
   - **Download ProjectX historical candles:** sign in via the data launcher,
     choose UTC dates, then click **Download history**. End date is exclusive.
     For example, September 1 to September 8 covers September 1–7 UTC.
   - **Import CSV:** upload a tick or one-minute candle CSV, up to 25 MB.
   - **Use this device's recorded ticks:** copies the local paper recorder's
     ticks into an immutable backtest dataset.
3. Select the saved dataset, session, model, fees and slippage. The default
   comparison runs each of the three scalp models individually plus all
   scalps together, each in a separate fresh paper account.
4. Click **Run backtest**. It runs without wall-clock replay delays. The time
   taken depends on dataset size and the number of strategies.
5. Click a comparison row to see its equity curve and trades. **Export full
   report** includes trades, decision reasons, settings, provenance and costs.
   Reports and datasets remain available after restarting the app.

The history downloader uses the **currently active MNQ contract** returned by
ProjectX. It requests one-minute bars in bounded daily windows, sorts and
validates them, handles empty windows, and excludes incomplete bars. It can
request up to 90 days per download, but the provider may supply a shorter
period. Check the **actual coverage** shown beneath the dataset selector.
It does not stitch or back-adjust contract rolls. Use one contract per file.
Availability is subject to your existing API/data entitlements; no additional
paid data service or AI subscription is used by this release.

## What the results mean

- Tick backtests reuse the paper engine's entry, stop, target and risk rules.
  Recorded prints preserve observed event order. They still approximate spread,
  queue position, liquidity and slippage; they are not broker fills.
- Candle backtests support the three scalp models. Signals use closed bars,
  entries use the next candle's open plus adverse slippage, and the structural
  stop/target are rechecked at that fill. If a candle contains both the stop
  and target, the stop wins. Time exits occur at the first eligible bar open.
- Candle VWAP uses HLC3 × volume. Candles do not reconstruct trade delta,
  footprint, exact VWAP, or volume-at-price. Original continuation/profile
  models require tick data in this backtester.
- Fees, slippage, net expectancy, profit factor, losing streaks, winning days,
  drawdown and a cost-stress result are reported. Tick drawdown evaluates
  observed tick marks; candle drawdown uses bar-close marks and can miss
  intrabar adverse excursions. The extra-cost column is a P&L sensitivity
  calculation, not a second replay with changed fills and risk lockouts.
- All configured daily/account limits still apply. Default maximum is three
  trades/day, two losing trades/day, $150+ net profitable-day stop, $400 bot
  loss limit, and up to $50 planned risk for scalps. Backtest settings can
  increase maximum trades/day to ten; they do not alter live settings or
  override other limits. A zero-trade result is valid and includes blockers.
- Input gaps cancel pending entries and reset indicator warmup. Trades spanning
  known gaps are flagged; they remain included in the backtest totals so the
  report does not hide their outcomes. Raw recordings cannot prove complete
  exchange coverage. News blackout and holiday calendars are still manual.

**Backtesting accelerates evaluation; replaying the same period does not create
new independent evidence.** Treat periods used for tuning as development data,
then evaluate unchanged rules on fresh, untouched dates.

## AI candidate testing

No trained AI is installed by default. The strategies currently use explicit
rules. A **single unfiltered tick-backtest result** can train the existing
logistic-regression candidate via **Train candidate from this result**.
Training requires at least 200 usable closed trades across 20 calendar days,
with enough observations in each chronological partition and both outcome
classes. Known gap-affected trades are excluded. Candle outcomes are not
accepted as training labels in this release.

Training uses one selected result, never pools repeated comparisons as if they
were independent trades, and saves a research candidate locally. It never
loads that model into the live paper engine or enables account orders.

To evaluate the candidate, select its original strategy, select a dataset
whose first date is AFTER all of its training/validation/test dates, check
**Apply saved AI candidate filter**, and run again. Dataset overlap and
strategy mismatches are rejected. A candidate trained on another device can
be copied as `data/candidate-model.json`. A pooled classifier is exploratory;
this is not autonomous learning or automatic strategy promotion.

## Bring your Windows recordings to the Mac

On the Windows PC, stop the bot and run this in its MNQ-Pilot folder:

```powershell
.\.venv\Scripts\python.exe -m pilot.cli export-ticks --output data/recorded-ticks.csv
```

Transfer `recorded-ticks.csv` to the Mac and use **Backtesting → Import CSV →
Trade ticks**. If it exceeds 25 MB, split it into chronological files, or copy
`data/shadow.sqlite` into a fresh Mac installation's `data` folder while BOTH
apps are stopped, then choose **Use this device's recorded ticks**. Do not
replace an existing Mac database with important local history. A clean shutdown
lets SQLite checkpoint its WAL; copy the complete database/WAL/SHM set if the
original still has those companion files.

The devices do not synchronize automatically. The entire `data/backtests`
folder can be transferred to a fresh installation while both apps are stopped
for saved datasets/reports. Preserve existing destination files. Do not copy
Windows `.venv` to the Mac; `.venv-macos` is created locally. API credentials
must be entered separately on each computer.

## CSV formats

Tick data (actual observed MNQ trades; `side` is optional):

```csv
timestamp,price,volume,side
2026-09-10T13:30:00.100Z,23000.25,2,buy
2026-09-10T13:30:00.200Z,23000.00,1,sell
```

One-minute candles (timestamp is the bar OPEN time):

```csv
timestamp,open,high,low,close,volume
2026-09-10T13:30:00Z,23000,23005,22998,23003,1200
2026-09-10T13:31:00Z,23003,23007,23001,23006,900
```

These examples illustrate format only and are not a useful test dataset.
Timestamps must include offsets. Rows must be chronological; candle timestamps
must be unique whole-minute boundaries. Prices must align to MNQ's 0.25 tick.
Use your own lawfully obtained data; label and keep synthetic inputs separate
from real market evidence. Files are validated, not independently authenticated.

## Windows and existing installations

Windows `.cmd` launchers remain included. A new Windows installation uses
`Start-Pilot.cmd` or `Connect-Topstep-Data.cmd` as before.

To update an existing 0.3 installation, back it up and shut down the app.
Copy only the new **pilot** and **dist** folders over the old ones, replacing
matching files. Preserve your old `config.json`, `data`, and environment.
Refresh the browser and confirm **v0.4.0**. For a new Mac installation, use
this complete package; no earlier ZIP is required.

## Validation and limits

The included automated suite checks existing paper/Practice safeguards,
next-bar causality, ambiguous stop/target ordering, gaps, time exits, cost
accounting, repeatability, historical download windows, candidate leakage
checks, isolated report persistence, and HTTP access protections. Mac shell
syntax and dashboard asset references are checked separately.

The implementation is Python source compatible with macOS and Windows.
Automated execution here is on Linux; Finder, Tk and caffeinate behavior on
an actual Mac and your authenticated ProjectX history access require local
verification. No historical profitability claim is made from software tests.

Run the suite on Mac with:

```bash
.venv-macos/bin/python -m unittest discover -s tests -q
```

## Sources

- [ProjectX historical bars](https://gateway.docs.projectx.com/docs/api-reference/market-data/retrieve-bars/)
- [ProjectX request limits](https://gateway.docs.projectx.com/docs/getting-started/rate-limits/)
- [Python on macOS](https://docs.python.org/3/using/mac.html)
- Strategy rules and rationale: `docs/SCALP-RESEARCH.md`.

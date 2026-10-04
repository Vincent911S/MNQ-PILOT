# TradingView research connection and interactive charts

## Scope and checkpoint — October 3, 2026 HST

User authorized the official TradingView MCP connection and interactive charting
alongside the MNQ PILOT agents. Baseline `dc8b93d`, feature branch
`codex/tradingview-research-charts`. This is a scoped presentation/integration
follow-up; it does not activate Visual Desk phases 4–6 or implement prop-firm
account modeling. Strategy, risk, execution and research calculations are unchanged.

## Official MCP: local connection

Configured `tradingview` in the user's local Codex configuration with the official
Streamable HTTP endpoint `https://mcp.tradingview.com/mcp`. The user completed
TradingView OAuth locally. The setup command exited successfully and explicitly
reported successful login. The configuration was read back and verified.

Only selected research/read tools are allowlisted: symbol search, OHLCV,
technical ratings, news, economic data/catalog, screener/data columns, and
explicit watchlist reads. Alert/watchlist mutation tools and implicitly mutating
`get_active_watchlist` are excluded. Local approval policy is prompt. Existing
Codex settings were preserved with a local configuration backup; no settings,
OAuth credentials or login details are stored in this repository.

**Authentication succeeded; authenticated tool/data validation remains pending.**
The currently running chat's tool inventory did not reload the newly registered
server. Start a fresh Codex session (restart the app if necessary), then verify
the TradingView tools load. First check: resolve MNQ using `search_symbols`, read
a bounded set of bars using the returned symbol, and report exchange, contract
versus continuous-symbol identity, interval, timestamps and entitlement/delay
limitations. Do not claim real-time CME delivery solely because Premium is active.
Do not enable write tools or send private trading ledgers for this read check.

This connection supplies tools to Codex/Astra; it does not install a model into
TradingView Desktop or activate MNQ PILOT's standalone M7 model/news process.
No external API inference service was activated by this change.

## Interactive chart

The master desk now uses locally vendored TradingView Lightweight Charts 5.2.1.
The npm archive's SHA-512 integrity was verified before extracting the production
standalone bundle; its SHA-256, source URL and version are in the manifest.
Apache license and upstream NOTICE are preserved. UI attribution and TradingView
link are visible. No runtime CDN request or TradingView sign-in is required.

- Candles and recorded volume, crosshair OHLC/volume readout, pan/zoom/pinch,
  fit-to-bars and latest-bar navigation.
- UTC chart time; surrounding evidence timestamps retain their labeled ET time.
- Click an available candle to select its recorded agent frame. Only the current
  evidence prefix is searchable; click selection cannot reveal future frames.
- Existing recorded-frame/current-workspace-fallback rules are preserved.
  Contract/run/connection changes reset the viewport. Refreshes preserve the
  user's visible time range; Fit bars resets it explicitly.
- Shadow markers remain observational. No broker controls, strategy recalculation,
  current-position overlays on archives or cross-contract joins are introduced.
- Missing volume remains absent; invalid prices, ambiguous timestamps, duplicate
  timestamps and inconsistent OHLC clear the interactive chart with an explanation.
- The original canvas chart is a labeled fallback if the library cannot initialize.
  Library resources are removed when the page is disposed.

This is the chart library, not the full TradingView website, Pine engine,
Strategy Tester, premium drawing suite or a TradingView data-feed license.
MNQ PILOT's selected source remains the price source. This change does not
expand historical data coverage or validate real-provider delivery.

## Verification

- Windows Python: **717 passed, 0 failed, 0 errored, 0 skipped**.
- JavaScript: **18 passed, 0 failed, 0 cancelled, 0 skipped**.
- Tests cover time normalization, malformed/duplicate bars, missing volume,
  viewport retention, identity reset, rewind clearing, marker attribution,
  readouts, disposal, archive/live separation and future-evidence exclusion.
- Real local-library browser rendering verified with isolated synthetic inputs:
  desktop and 390px phone layout, candle-to-frame click, empty state, Fit bars,
  no horizontal phone overflow and no browser warnings/errors observed.
- No authenticated trading test or runtime database migration occurred.
- Remote CI and macOS GUI verification are not claimed for this checkpoint.

The synthetic preview is `http://127.0.0.1:18767/`, launched by the ignored
`reports/tradingview-preview.py`, with isolated state beneath
`reports/tradingview-qa/runtime`. Entries and adaptive research are disabled.
Preview numbers are synthetic and do not establish strategy performance.

## Confirmed next research target

Topstep **$50K Trading Combine**, followed by **Express Funded Standard** payout
modeling with five non-consecutive winning days of at least **$150 net P&L** per
payout cycle. This is the user's selected target, not a new production config.
Five winning days alone do not represent all payout conditions. Before modeling,
freeze the applicable dated rules, fees, payout cap/split, post-payout loss floor,
subsequent-cycle requirements and account/product-specific exceptions. Reuse M6
for a real-data baseline and keep Practice certification separately gated.

## Changed files

- `MNQ-Pilot/dist/interactive-chart.js`: chart adapter and input validation.
- `MNQ-Pilot/dist/vendor/lightweight-charts.js`, `.LICENSE`, `.NOTICE`,
  `.manifest.json`: pinned third-party library and provenance.
- `MNQ-Pilot/dist/desk.js`, `index.html`, `style.css`: chart/agent integration.
- `MNQ-Pilot/pilot/server.py`: explicit static routes only.
- `MNQ-Pilot/tests/test_interactive_chart.js`, `test_visual_frontend.js`,
  `test_server.py`: chart and route verification.
- This report, `SESSION-HANDOFF.md`, `CURRENT_ARCHITECTURE.md`,
  `MIGRATION_ROADMAP.md`, `AGENTS.md`: scope and continuity.

## Official references checked

- [TradingView official MCP](https://www.tradingview.com/mcp/docs)
- [Codex MCP setup](https://learn.chatgpt.com/docs/extend/mcp?surface=cli)
- [Lightweight Charts](https://tradingview.github.io/lightweight-charts/docs)
- [Topstep payout policy](https://help.topstep.com/en/articles/8284233-topstep-payout-policy)

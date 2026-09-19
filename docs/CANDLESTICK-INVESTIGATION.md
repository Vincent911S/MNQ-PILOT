# Candlestick display investigation — 2026-09-18

M1 acceptance and M2 are paused. Investigation starts at `da0b9e0` on
`codex/m1-closeout`. Strategy, risk, order handling and readiness gates are unchanged.

## Reproduced failure and history comparison

The isolated provider check authenticated and acknowledged `CON.F.US.MNQ.Z26`,
downloaded 5,611 one-minute bars, then failed warmup with zero received prints.
The saved state and live dashboard have no `market.bars`; the renderer therefore
correctly shows its empty state. The original run discarded its underlying
exception, so its precise failure stage cannot be retroactively proved.

A synthetic reproduction returns validated history and an empty final-minute
response. `download_bars` rejects the empty dataset, and `begin_history` resets
the engine market. None of the downloaded bars reaches the dashboard. A missing
contiguous tail or no live receipt across the seam also rejects the handoff.
These are valid trading safeguards but should not hide historical chart context.

The baseline `c2f2db9` already has the empty-tail validation, strict seam/live
buffer checks, and reset-on-failure behavior. `dist/app.js` was unchanged from
that baseline through `da0b9e0`. `3bf4ed7` changed subscription acknowledgement,
not historical publication or chart rendering. An epoch in the saved capture
proves acknowledgement succeeded in that run. No evidence identifies a specific
commit with successful authenticated chart rendering; the user's prior working
application is the reported reference, not a fabricated known-good Git result.

## Data path and bounded correction

Provider OHLC -> `download_bars` CSV -> `read_bars` validation -> `load_history`
was working. Publication stopped before `historical_handoff` could replace
`engine.market`. `Market.snapshot` then returned an empty bar list through
the polled HTTP `/api/state` endpoint (the frontend does not use a WebSocket).
`render`/`drawChart` consumed that empty list. Calendar readiness is diagnostic
and does not gate the canvas. Contract identity was MNQZ6 throughout the capture.

The fix retains at most 100 validated OHLC bars in a display-only App buffer.
It publishes `chart.bars` separately from `market.bars`. Nothing is inserted
into the strategy market, journal, replay inputs, indicators or readiness.
Observed market bars take precedence: only historical minutes strictly before
the first displayed market minute are combined, with a 100-bar output limit.
No synthetic gap-filling, duplicate minutes or fabricated trades are introduced.
Changing source/contract via Connect clears the display buffer. Cancellation
checks and the existing App lock protect publication from obsolete workers.

The UI uses this chart series and labels historical reference candles. Safe
diagnostics expose stage, validated row count, and a fixed error category; raw
provider exception messages, credentials and payloads are not logged. The
original trading warmup failure/fallback behavior remains intact.

## Verification

Windows Python 3.12.10: **332 passed, 0 failed, 0 errored, 0 skipped**.
Four new tests cover empty-tail display retention with an unseeded engine,
live overlap precedence and unfilled gaps, successful handoff uniqueness, and
source-change clearing. Existing golden replay and strategy tests pass unchanged.
The first normal-permission reproduction failed before the implementation;
the sandbox-only attempt was blocked by Windows temp-directory permissions.

Authenticated recheck at approximately 20:48 New York on 2026-09-18 downloaded
12,511 MNQZ6 bars. The new diagnostic identified a validation failure at
`tail_download`; no live receipts arrived. The precise raw provider exception
remains intentionally undisclosed. A screenshot and DOM inspection confirmed
100 real historical candles render and remain after failure/Stop. Latest candle:
2026-09-18 16:59 New York. This matches the reproduced failure boundary, without
claiming the original discarded exception was recovered.

The feed was stopped, entries disarmed and no positions/orders created.
Evidence is ignored under `.local-backups/candlestick-investigation/`. Captured
lifecycle replay is `parity: true`, 5 records, 1 epoch, zero prints, using the
exact isolated capture code. Replay correctly rejected the later workspace
code digest; no expected outcomes or code-hash guard were bypassed.
Final Windows suite: 332/0/0/0 in 10.655 seconds.
Active-session prints, automatic reconnect, and provider handoff continuity are
not established by these offline tests. Do not resume M1 acceptance on the
strength of historical candles alone.

Follow-up verification: exact commit `cfc16ea1b10464ef56448d0e0ae1ccb23e2095f9`
passed [CI run 35410774972](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35410774972).
Windows and macOS, Python 3.11.9 and 3.12.10: each 332 passed, zero failed,
errored or skipped. Authenticated macOS operation remains untested.

The next requested validation was checked at Friday 2026-09-18 14:53 HST
(20:53 New York). No fresh provider attempt was made during weekend closure.
[CME's Micro E-mini hours](https://www.cmegroup.com/articles/faqs/micro-e-mini-equity-index-futures-frequently-asked-questions.html)
place the next regular opening at Sunday September 20, 18:00 New York / noon
Hawaii, subject to exceptions and provider availability. This schedule check
does not retroactively prove the exact exception in the original failed run.
Active-session verification remains blocked until fresh market data is available.

Changed files: `pilot/server.py`, `dist/app.js`, `tests/test_chart_history.py`
inside `MNQ-Pilot/`, this report and `docs/SESSION-HANDOFF.md`.

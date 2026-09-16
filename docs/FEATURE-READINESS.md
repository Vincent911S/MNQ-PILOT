# Calendar-aware coverage and per-feature readiness

Phase implemented on `feat/feature-readiness`, based on verified remote checkpoint
`f6a567a`. First real runtime migration passed before implementation; see
[RUNTIME-MIGRATION-VERIFICATION.md](RUNTIME-MIGRATION-VERIFICATION.md).

## Interface and trading boundary

`Market.feature_readiness(as_of=None, calendar=None, paused=False)` returns
structured diagnostics. `FeatureReadiness` is a frozen dataclass and `Status` a
string enum with exactly `ready`, `warming_up`, `stale`, `unavailable`, `invalid`.
Each feature includes reason codes, required/observed/missing minute counts,
the required window and data basis. The enclosing result includes schema version,
evaluation time, calendar version/hash and `controls_trading: false`.

The same evaluator is reusable by live tick state, tick replay, historical seed
and candle backtests. API location:
`/api/state → market_data.feature_readiness`. Completed backtest results include
`feature_readiness` at their final event time. Live API evaluation uses UTC wall
time and paused/stopped state; offline evaluation defaults to the market's last
event time, preventing old replay dates from being marked stale merely because
they are historical. Consumers must join the enclosing contract/dataset identity.

No signal formula, strategy parameter, risk rule, entry/exit rule, order logic,
fill model or existing `market.ready` gate was changed. Readiness is diagnostic;
strategies/agents do not consume it as an execution permission in this phase.
The existing dashboard ready indicator still follows its original logic. No
new UI controls, live execution or research promotion were enabled.

## Feature requirements

| Feature | Required evidence |
| --- | --- |
| Session VWAP | Every expected completed minute from the existing configured VWAP anchor, plus an available VWAP value and matching anchor. Current forming-minute contributions remain provisional. |
| VWAP slope | Session VWAP coverage plus the existing three stored VWAP samples. |
| Current profile | Scheduled minutes from the futures session boundary and an available profile for that session. |
| Previous-day POC/VAH/VAL | Entire expected prior open session, with exact session identity. An older available day cannot substitute. |
| Previous-week POC/VAH/VAL | All expected minutes of the previous analytical week; known closures are excluded, unknown schedules block readiness. |
| Week-to-date profile | Current analytical week's scheduled minutes through the completed-minute watermark and an available value. |
| ATR | Full existing 15-bar window, with actual input timestamps matching scheduled minutes; the existing shorter-window numerical fallback is not labeled fully ready. |
| EMA5 / EMA9 | At least their named periods and verified coverage across all retained closes, matching the existing EMA recomputation input. |
| Range6 | Six actual closed bars matching scheduled minutes. |
| Bar delta | The latest scheduled closed bar, nonzero volume and full classified-volume coverage. Candles cannot provide this evidence. |
| Overnight high/low; order book | `unavailable / FEATURE_NOT_IMPLEMENTED`. This phase does not invent or calculate those features. |

Leading/trailing missing coverage is `warming_up`; internal gaps or observations
outside a verified schedule are `invalid`. Unverified calendars, unavailable
values or missing classified trades are `unavailable`. Future observations are
`invalid`. Current features become `stale` after the existing stale threshold or
when paused/stopped. Complete historical prior-day/week levels do not expire just
because the live feed ages; their expected session/week identity still must match.

Examples: many recent bars can make ATR ready while a session VWAP remains
warming because the session opening is absent. An internal session gap makes
VWAP invalid even if the most recent ATR window is complete. A historical seed
already discards the pre-gap bar tail; EMA readiness follows the retained input,
not bars that the existing algorithm no longer uses.

## Calendar policy and assumptions

`calendar-coverage.json` is a separately versioned **coverage** policy. It does
not reuse risk `closed_dates`, conservative flatten times or paper entry windows
as exchange-calendar evidence. Calendar calculations use UTC-aware timestamps
and IANA New York timezone boundaries, including DST. Existing analytical
futures dates retain the 18:00 New York boundary; these are not a new CME clearing
trade-date implementation for holiday-merged sessions.

Regular intervals model the published Micro E-mini schedule and daily halt.
The policy excludes weekends and scheduled maintenance. Contract-expiry Fridays
are conservatively unverified because contract-specific expiry handling is not
implemented. [CME Micro E-mini FAQ](https://www.cmegroup.com/articles/faqs/micro-e-mini-equity-index-futures-frequently-asked-questions.html).

The shipped calendar covers regular dates in **2026**. Holiday-affected ranges
listed on CME's calendar remain explicitly **unverified**, rather than guessing
early-close times or treating every holiday as fully closed. CME notes that
holiday hours can change and are finalized closer to the date. Other years are
out of range. This is not a complete verified annual holiday timetable.
[CME trading hours and holiday calendar](https://www.cmegroup.com/trading-hours.html).

Reviewed overrides can provide closed dates (`[]`) or ordered local intervals
for early closes, late opens or special breaks. Interval endpoints use a day
offset and local whole-minute time, e.g. `-1 18:00` is the preceding date's
18:00. Overlapping/reversed intervals are rejected. A deliberately fictional
shortened-session test might use:

```json
{"overrides": {"2026-09-15": [["-1 18:00", "0 13:00"]]}}
```

Do not copy this example as an official holiday schedule. Review provider/CME
evidence before updating the policy, retain the source and change its version.
The policy is loaded once per process; restart after a reviewed change. Missing
or malformed policy falls back to unavailable calendar diagnostics rather than
breaking the existing dashboard. No network calendar dependency runs at startup.

## Evidence and limitations

`CoverageLedger` tracks observed completed minutes and candle-origin minutes,
retaining approximately 35 days with pruning at session changes. Historical seed
adds validated bar timestamps; live observation completes a seen minute when the
next bucket arrives. A partial first live minute is not assumed complete.
The existing verified history handoff provides its seam as the live coverage
start. Market resets after gaps create a fresh ledger. Candle backtests register
their actual completed bar timestamps directly.

Minute presence is a coverage proxy, not proof of packet-perfect tick delivery.
Zero-trade minutes without explicit bars cannot be distinguished from missing
data and remain unobserved. Scheduled closures are excluded; gaps are never
filled with invented bars. Candle-derived values retain `candle_approximation`
basis even when coverage is ready. Ready means sufficient evidence under the
declared policy, not exact tick VWAP/profile, predictive validity or permission
to trade. Provider-level sequence/gap evidence is still future work.

Research source fingerprints change because market/backfill code now contains
diagnostic observers. The existing adaptive system may start a fresh research
identity rather than reuse older selector state. Its selection rules and strategy
parameters are unchanged. Backtest code identity now includes the readiness
modules; the separate calendar content hash is included in readiness output.

## Verification and remaining work

Tests cover regular sessions, insufficient history, internal gaps, prior-session
identity, full previous-week coverage, weekends/Sunday open, both DST transitions,
daily halts, explicit closed/shortened sessions, unverified holidays/expiry/year,
stale/paused/future data, candle order-flow limits, day rollover, bounded evidence
retention, API serialization and non-mutating deterministic diagnostics. Existing
strategy/risk/execution tests remain in the full suite. Exact final test totals
are recorded in [SESSION-HANDOFF.md](SESSION-HANDOFF.md).

macOS is untested; only Windows offline validation is claimed. No broker order
or authenticated market session was run. The verified runtime database/backup
were rechecked read-only after implementation and still retain all original rows.

Recommended next phase, **only after approval**: connection-gap/epoch evidence
and robust reconnect recovery through a shared replayable market-state boundary.
Before enabling readiness-based trading gates, separately review holiday
overrides, data-quality policies and shadow/backtest compatibility evidence.

Files: `MNQ-Pilot/calendar-coverage.json`, `pilot/coverage_calendar.py`,
`pilot/readiness.py`, observers in `pilot/market.py`, `pilot/backfill.py` and
`pilot/backtest.py`, API integration in `pilot/server.py`,
`tests/test_readiness.py`, `tests/test_server.py`, plus the phase, migration,
architecture, roadmap and handoff documents. Paths beginning `pilot/` or `tests/`
are relative to `MNQ-Pilot/`.

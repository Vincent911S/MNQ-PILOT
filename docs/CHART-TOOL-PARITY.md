# Local chart toolkit: delivered and pending

This is an original, local, read-only toolkit built around the bundled Lightweight Charts renderer. It does not claim TradingView study values or access TradingView chart data. All annotations stay in the browser by contract and recorded run; they do not enter research, strategy, risk or execution code.

| Area | Delivered in this increment | Pending or intentionally distinct |
| --- | --- | --- |
| Chart navigation | Candles/close line, 1/3/5/15/30/60 minute choices, wheel/pinch zoom, zoom buttons, fit, pan, crosshair readout. Higher intervals require every constituent recorded minute to be complete; gaps remain empty. | Custom session calendars and tick/volume/range bars. |
| Lines | Horizontal and vertical lines, trend line, ray, extended line, three-point parallel channel. | Freehand brush and advanced multi-segment paths. |
| Shapes and notes | Rectangle zone, note, Fibonacci retracement and three-point impulse/retrace extension, price/time measure, long/short configurable risk/reward annotation. The risk/reward tool has no order authority. | Order-entry widgets, proprietary TradingView drawing implementations, automatic pattern detection. |
| Editing | Select on chart or list, drag a selected anchor or drawing body across recorded bars, move an anchor by selecting A/B/C then a recorded bar, color, width, solid/dash/dot, lock, hide, delete, clear, undo/redo, magnet to recorded OHLC, bounded contract-and-run-scoped local persistence. | Cloud sync, shared drawings, cross-device history. |
| Display studies | SMA, EMA, Bollinger bands, Wilder RSI, Wilder ATR with configurable periods and gap-reset warmup. RSI and ATR have separate display panels. | Additional studies, alert engines, strategy connections. |
| VWAP | Segment-level trade VWAP from the order-flow API; optional time series and standard-deviation bands only when the API supplies exact cumulative trade VWAP and dispersion at each candle cutoff. A separate TradingView VWAP reference overlay accepts only supplied, available-at-cutoff values from the local reference contract. Missing values stay unavailable. | Live TradingView API study connection, point-in-time external data licensing and independent provider assurance. |
| Evidence | Traded-volume footprint and profile, provider-classified buy/sell/unknown, anonymous visible liquidity and typed agent/research status. | Full-depth or institutional identity claims. |

Indicators calculate on recorded bars only and reset after a missing interval. A current one-minute candle may change as receipts arrive; multi-minute bars require explicit completion of every source minute. Values shown in this toolkit are display-only and are not a candidate promotion or Practice certification.

Browser acceptance on October 8 verified rectangle creation/dragging/undo, note
persistence after reload, zoom/fit, interval changes and study toggles using the
preserved real archive. The 390px mobile viewport has no document overflow.
The final frontend suite has 66 passing tests, including 19 toolkit tests.
Derived chart labels retain cent precision rather than rounding VWAP to an MNQ
trade tick. This affects display only; instrument tick size remains unchanged.

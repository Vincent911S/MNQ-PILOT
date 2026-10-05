# Practice non-price quote handling (v9)

October 5, 2026 HST; branch codex/practice-strategy-desk, starting from d2566f8.

## Confirmed cause

At 12:34:27 HST, the instrumented v8 execution latched Missing event timestamp
while processing a GatewayQuote. The retained allowlisted fields establish
matching identity and lastUpdated, with bestBid/bestAsk/lastPrice/price/timestamp
all absent. The full raw message was not saved; additional fields are unknown.
The parser unnecessarily required a price-event timestamp before deciding
whether a quote patch actually updated either side of the book.

The run recorded 2,281 trade receipts, 100 broker readbacks and four completed
minute candles. It stopped before the 16-candle history threshold, with no
signals, order intents or trades. FINAL and receipt/journal integrity verified;
flat at final readback and unchanged balance. The normal safe shutdown released
its reservation; original artifacts remain unchanged.

[ProjectX event documentation](https://gateway.docs.projectx.com/docs/realtime/)
describes quote timestamp separately from lastUpdated and trade events separately
from quotes. Its complete example does not establish an omission policy. The
sparse-patch handling here is based on captured provider evidence, not a claim
that the documentation guarantees timestamp omission or complete snapshots.

## Narrow fix

Check message structure, subscription and contract/symbol identity as before.
For GatewayQuote only, if neither bestBid nor bestAsk exists, retain diagnostic
observation and skip that row. Do not parse/substitute its time or update prices,
price event/receipt times, trade state, queue sequence, candles or features.
Subsequent real market updates continue normally on the same connection.

Any present side, including explicit null, still goes through timestamp/price
validation. Actual trade messages still require timestamp, price and volume.
No lastUpdated/receipt-time fallback, stale-data relaxation, reconnect, order
retry or strategy/risk/sizing/bracket change is introduced. A lastPrice-only quote
is never treated as a trade print.

## Verification

Reconstructing the captured allowlisted message shape against the preserved
prior source produces Missing event timestamp; current source ignores it and
leaves prices unset. Eight new offline regressions cover empty initial state,
no freshness refresh, continued valid messages/receipt sequencing, missing price
timestamps, null prices, missing trade timestamps, identity mismatches and no
quote-to-trade substitution. Full Windows suite: **860 passed, 0 failed, 0 errored,
0 skipped**. UI unchanged; last JavaScript result 40 passed.

No real-provider v9 execution has yet been verified. Earlier uninstrumented
connection faults cannot retrospectively be attributed to this message shape.
Multi-contract fills/protection and candidate profitability remain unverified.
Keep the existing bounded approval, fresh preflight and local user confirmation
before the next attempt; preserve all previous outcomes. macOS remains untested.

## Exact files

- MNQ-Pilot/pilot/practice_smoke_feed.py
- MNQ-Pilot/pilot/practice_policy.py
- MNQ-Pilot/tests/test_practice_metadata_quote.py
- docs/PRACTICE-METADATA-QUOTE-FIX.md
- docs/SESSION-HANDOFF.md
- docs/CURRENT_ARCHITECTURE.md
- docs/MIGRATION_ROADMAP.md

No runtime recordings, account identities or credentials are committed.

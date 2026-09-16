# M1 increment 1: ingress identity, history cache and observed coverage

Follow-up: [M1 increment 2](RECORDING-PROVENANCE.md) now adds persistent receipt
provenance and contract-separated export. This document records increment 1's
original scope; its persistence limitation is superseded by that follow-up.

Implemented 2026-09-16 on `feat/market-data-foundation`, based on the verified
connection-cancellation fix `8c26fdf`. This is the first bounded increment of
the approved market-data foundation phase, not completion of all M1 gates.

## Behavior delivered

Live dashboard trade callbacks now create an immutable `TradeEvent` carrying
the actual contract ID, connection ID, local receipt sequence, UTC event and
receipt timestamps, provider and schema version. The app rejects a wrong-contract,
obsolete-connection or stopped-feed event before forwarding its original price,
volume, side and event time to the existing `Print` processing path. Equal-time
prints remain separate observations. The local sequence is not a provider
sequence and cannot prove network-level deduplication or loss.

Historical startup reuses validated completed bars from a new contract-specific
cache under ignored `data/history/v1/`. Each atomic JSON cache contains:

- Explicit provider, contract ID, schema version, one-minute resolution,
  bar-open convention and exclusion of partial bars.
- Requested interval bounds, retrieval/save time, CSV content and its SHA-256.
- A contract-hashed filename, avoiding provider identifiers in filesystem paths.

All cache reads reuse `historical.read_bars` validation through a disposable
temporary file. Corruption, incompatible metadata, malformed bars, duplicate
timestamps, partial-minute timestamps or future completion claims become a full
cache miss. Legacy CSV files are ignored and remain untouched. The digest checks
accidental corruption, not authenticity against someone able to rewrite the
local file and digest together.

Startup downloads missing runs and always downloads the final live-handoff
minute fresh. It does not cache the absence of bars: an unobserved interval is
requested again on a later startup. Multiple missing runs are paced; more than
14 runs falls back to a full-range download to bound fragmented requests.
Cache writes use a unique same-directory temporary file, flush/fsync, close,
then atomic replacement. Failed replacement preserves the old file; cancelled
writes clean up their temporary file. A cache permission/I/O failure does not
discard otherwise valid downloaded history.

The existing seed functions still calculate features and perform the same
history/live handoff. Requested lookback remains 14 calendar days plus the seam
minute. Full calendar-aware coverage and automatic reconnect backfill are not
introduced here. The one-minute seam wait remains; this increment reduces
redundant retrieval rather than guaranteeing immediate readiness on every start.

## Diagnostic API additions

`/api/state` adds a `market_data` object:

- `connection_id`: identity of this app connection attempt.
- `last_received_event`: the latest accepted-identity receipt envelope, before
  the existing freshness and out-of-order checks. It is not proof that the
  strategy consumed that event or approved a trade.
- `history_coverage`: requested bounds, observed count, first/last bar,
  contiguous tail, unobserved intervals/minutes, contract ID, reused bar count
  and cache-write status.
- `coverage_controls_trading: false`: these diagnostics do not add or replace
  entry/risk gates in this compatibility increment.

Coverage explicitly states `session_coverage: unverified`. Missing wall-clock
minutes can be exchange closures, zero-trade minutes or missing data; no new
calendar rule guesses which. Candle VWAP and uniform one-point profiles remain
labeled approximations. The existing indicator-ready flag is unchanged and is
not promoted to a session-completeness guarantee. Stop, source replacement,
history failure or a data pause clears historical coverage diagnostics.

The API fields are additive. No dashboard layout or trading-control change is
included; consumers can inspect these fields without changing existing handlers.

## Compatibility and storage boundaries

No changes were made to signal formulas, strategy parameters, entry/exit rules,
risk budgets, order submission, Practice runner or paper fill models. Caching
can reuse previously fetched completed bars; provider revisions to older cached
bars are not automatically detected. Removing the new disposable cache forces a
fresh retrieval. A refresh/invalidation policy for provider revisions is a future
increment; immutable local cache provenance must not be mistaken for immutable
provider history.

New receipts are presently in memory and exposed in state. Existing SQLite
recordings still lack contract identity; their provenance has not been inferred
or repaired. Database schema, existing account state, runtime files and old
caches were not migrated or touched during implementation/testing. A future
persistent-event migration requires a consistent runtime backup and explicit
legacy unknown-contract handling.

`connection_id` changes for an app Connect action, not every internal WebSocket
reconnect. Provider sequencing, book epochs and gap recovery remain future work.
The earlier cancellation guards continue to protect startup callbacks. Existing
disconnect handling still pauses data and warms from fresh observations.

## Verification

Full offline Windows suite: **189 passed, 0 failed, 0 errored, 0 skipped**
(6.607 seconds). This includes 21 additional tests:

- Cache identity, legacy isolation, integrity/schema checks, invalid bars,
  cancelled writes/downloads, failed atomic replacement, range validation,
  fragmentation fallback, gaps and cache hits.
- Exact feature/signal equality for original versus cached seeds followed by
  identical prints; no arithmetic tolerance masks drift.
- Full startup cache reuse, unchanged handoff state, fresh seam download and
  cache-write failure fallback.
- Frozen ingress envelopes, equal-timestamp receipts, invalid identities,
  contract/connection rejection and the actual stream-to-event adapter.
- Observed gaps/tails, empty input, duplicates and UTC normalization across
  both US DST transitions. Existing session-boundary tests also remain passing.

All transport tests are synthetic/mocked; no credentials, market connection or
broker orders were used. Temporary resources are explicitly closed. macOS
execution and real-provider cache/revision behavior remain unverified.

## Remaining M1 work

1. Persist contract-aware event provenance with backup/restore and legacy-data
   handling; integrate replay/export consumers without assuming old contract IDs.
2. Define verified calendar/session coverage and per-feature readiness, including
   the intended overnight interval and exact-versus-approximate feature policy.
3. Implement reconnect recovery and a shared replayable market-state boundary,
   with golden decisions and gap/rollover fault tests.
4. Validate Windows/macOS behavior and formalize cache refresh/retention policy.

No release tag, remote push, merge, AI agent, live execution or risk-policy
promotion is part of this increment.

Files in this increment: `pilot/market_data.py`, `pilot/history_cache.py`,
`pilot/server.py`, `tests/test_market_data.py`, `tests/test_history_startup.py`
(all under `MNQ-Pilot/`), this document, and documentation status pointers in
`CURRENT_ARCHITECTURE.md` and `MIGRATION_ROADMAP.md`.

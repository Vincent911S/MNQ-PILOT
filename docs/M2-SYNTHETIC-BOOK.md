# M2 increment 2: synthetic depth state

Authorized on 2026-09-18, from `8be8a7e`, branch `codex/m2-synthetic-book`.
Astra Medium designs/reviews the integrity boundary; Sol implements the scoped
module and tests. This is a synthetic protocol model, not a ProjectX adapter.

## M1 dependency assessment

M1 remains **CONDITIONALLY COMPLETE / LIVE VALIDATION PENDING**. Active candle
delivery, historical/live handoff, reconnect and nonempty real replay remain
open. This increment consumes constructed depth messages only. It neither
imports the application transport nor assumes those live paths are sound.
Dependent live integration remains gated; the scheduled Sunday follow-up stays
unchanged. No credentials, runtime database access or live provider calls.

The previous depth-contract implementation `8be8a7e` passed all four
[CI jobs](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35411371628):
Windows/macOS, Python 3.11.9 and 3.12.10, each 349 passed, zero failed/errored/skipped.

## Deterministic protocol

- The book is explicitly synthetic-only and single-writer. Provider is fixed
  to `synthetic`; contract, connection, epoch and Decimal tick size are fixed
  for its lifetime. Reconnect invalidates the old instance and creates a new one.
- Only an explicit bounded-depth snapshot can bootstrap. Top-of-book snapshots
  cannot imply a depth ladder. Empty/one-sided/locked observations are not a
  claim that downstream metrics or trading are ready.
- Frozen views distinguish EMPTY, OBSERVED, INVALID and STALE. OBSERVED means
  internally consistent synthetic state, never full-book completeness or live
  readiness. Exposed levels are immutable and cleared on invalidation/staleness.
- Synthetic local receipt numbers must advance by one per update. Optional
  provider sequencing is a separate fixed mode selected at first bootstrap;
  when present, updates also advance that number by one. These synthetic rules
  are not assertions about ProjectX payload or delivery semantics.
- SET supplies absolute level quantity; DELETE requires an existing level.
  Updates validate a candidate before publication. Crossed state, size overflow,
  missing deletes, sequence errors or decreasing timestamps invalidate the book.
  No implicit truncation, gap filling or partial publication is allowed.
- Foreign identities are rejected without poisoning the current book. Active
  identity failures require a new snapshot. Sequence/time high-water marks
  survive invalidation, including rejected active-stream inputs; recovery
  snapshots must advance beyond those sequence marks. A failed mutation's
  receipt identity cannot be reused to restore the book from an old snapshot.
- Freshness uses an explicit aware observation time, never the wall clock.
  Staleness latches until a fresh snapshot; a lone later update cannot repair it.
  Consumers must perform the explicit freshness check before treating a view as
  current. Bootstrap alone does not establish real-time freshness.

## Scope limits and next decision

No feature metrics, UI, persistence, provider adapter or strategy integration.
Existing signals, risk rules, execution and market calculations are unchanged.
No capability evidence is promoted by passing synthetic tests. Future adapters
must verify entitlement, bootstrap, absolute-vs-relative updates, deletion,
batch boundaries, sequence scope and recovery before mapping into any model.

Next proposed scope is an independently reviewed set of synthetic book-derived
observations with explicit unavailable states and units. Before approving it,
define whether partial depth is sufficient for each observation. Live integration
still requires M1 and provider evidence. Astra Medium is recommended for this
order-flow design; do not start the next increment automatically.

## Verification and changed files

Windows Python 3.12.10 full offline suite: **362 passed, 0 failed, 0 errored,
0 skipped**, 11.107 seconds. There are 13 new book-state tests; the combined
depth-contract/book focused run passes 30 tests. Tests cover deterministic
replay, immutable output and fixed identity, bounded atomic mutations, equal
timestamps, sequence modes/errors, foreign inputs, age checks, explicit reset,
and rejected-message high-water protection during recovery. Review added typed
manual reasons, read-only configuration and separate seen/accepted watermarks.

`OBSERVED` is not permission to trade. No existing strategy/market/replay module
imports the new book. The freshness boundary is age strictly greater than the
configured threshold; a check before the last accepted receipt raises an error.
Pre-bootstrap updates are rejected without creating a book; recovery protections
apply after a snapshot has established state. New-increment macOS CI remains
pending at commit time; no authenticated macOS operation is claimed.

Changed files: `MNQ-Pilot/pilot/depth_book.py`,
`MNQ-Pilot/tests/test_depth_book.py`, `docs/M2-SYNTHETIC-BOOK.md`,
`docs/SESSION-HANDOFF.md`, `docs/CURRENT_ARCHITECTURE.md`,
`docs/MIGRATION_ROADMAP.md`. No runtime artifacts or databases were modified.

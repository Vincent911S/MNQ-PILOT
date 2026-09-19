# M2 increment 1: depth input contracts

Authorized 2026-09-18 from `e8dc1b6`, branch `codex/m2-depth-contracts`.
Reasoning assessment: Astra Medium for boundary design/review; Sol implements
the scoped dataclasses and synthetic tests. No parallel architecture redesign.

## Deferred M1 risk assessment

M1 remains **CONDITIONALLY COMPLETE / LIVE VALIDATION PENDING**, not accepted.
The new module is not imported by live ingestion, replay, UI, strategy or risk.
Its tests construct synthetic messages without credentials or runtime databases.
It therefore does not assume that live prints, bars, handoff or reconnect work.
Those unverified paths block live integration, not this isolated schema work.

## Contract and capability boundary

Use immutable validated messages with explicit provider, contract, connection
epoch, aware UTC-normalized event/receipt times and local receipt ordering.
Optional provider ordering is a separate field; local ordering cannot certify
provider completeness. Prices use integer ticks with explicit tick-size units.
Snapshot scope distinguishes top-of-book from bounded depth; neither claims
the full exchange book. Bid/ask ordering, unique prices and crossed-book checks
reject malformed snapshots. Updates explicitly distinguish SET from DELETE.

Capability evidence defaults to unknown. Entitlement, bootstrap/update semantics
and recovery evidence are independent assertions requiring a reviewed reference.
A reference string is an audit pointer, not automatically verified evidence.
No message or capability flag activates trading or declares a live book ready.

Concrete types: `DepthEnvelope`, `BookLevel`, `DepthSnapshot`, `DepthUpdate`,
`DepthCapabilityEvidence`, with explicit side/operation/scope enums. Snapshots
and updates carry finite positive Decimal tick sizes; floats are rejected.
DELETE uses quantity=None, SET requires a positive strict integer. Snapshot
iterables are consumed through at most 1,001 levels per side to enforce the
1,000-level limit without first materializing an unbounded iterable. Locked
bid/ask prices are structurally allowed, not certified as trading-ready.

## Verification and changed files

Lead review required bounded iterable consumption before copying; the new test
verifies that boundary. Focused tests: 17 passed. Full Windows Python 3.12.10
offline suite: **349 passed, 0 failed, 0 errored, 0 skipped**, 10.995 seconds.
No live provider call or runtime DB access occurred. New-increment macOS CI is
pending at commit time; prior candle-fix CI passed on both platforms.

Files: `MNQ-Pilot/pilot/depth_contracts.py`,
`MNQ-Pilot/tests/test_depth_contracts.py`, `docs/M2-DEPTH-CONTRACTS.md`,
`docs/SESSION-HANDOFF.md`, `docs/M1-CLOSEOUT.md`,
`docs/CURRENT_ARCHITECTURE.md`, `docs/MIGRATION_ROADMAP.md`.

## Deliberately deferred

No ProjectX depth payload mapping, authentication/subscription, snapshot builder,
order-book state machine, persistence migration, strategy integration, or new
feature calculation. No microprice, imbalance, absorption, exhaustion or
pulling/stacking claim is made from these schema-only tests. Existing market
calculations are not duplicated. Provider entitlement and actual depth snapshot,
update, sequence and reset semantics must be verified before adapter design.

Next proposed increment: separately reviewed deterministic synthetic book
bootstrap/update/invalidation semantics. Assess M1 dependencies again before
implementation; any live adapter remains gated on provider evidence and M1
live validation. Do not start the next increment automatically.

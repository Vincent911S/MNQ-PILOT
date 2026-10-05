# Practice startup revalidation (v8)

October 5, 2026 HST; branch `codex/practice-strategy-desk`, based on `1bda1b8`.

## Evidence and cause

The launcher created its plan at 03:47 HST. After interactive setup, execution
began at 11:46 HST and immediately requested SESSION_CLOSED_OR_UNVERIFIED.
FINAL reports NO_VALIDATED_MARKET_SNAPSHOT because no validated market snapshot
ever arrived. Zero receipts, signals, mutation intents, entries or trades were
recorded. Two broker readbacks showed empty exposure and unchanged balance.

The local calendar blocks this closed interval and allows startup again at
12:00 HST (22:00 UTC). This attempt supplies no new evidence about the original
intermittent connection failure, which remains unexplained.

The local approval expired at 06:46 HST, several hours before execution began.
The old startup path checked it only before collecting credentials/console
consent. Fresh account preflight after consent did not recheck approval expiry.
This was an application authorization defect; the independent session guard
prevented orders in the observed attempt.

## Fix

One startup validator requires the on-disk manifest to match the originally read
manifest, both approval flags, exact source hashes, an unexpired <=24-hour
approval and the existing session check. Apply before reservation/credentials,
after credentials, after initial preflight, after console confirmation and after
the final preflight immediately before feed startup. Replacement/revocation,
code changes, expired permission or a newly closed session stop startup.

The active-run order/protection lifecycle is untouched; expiry of startup consent
does not disable protective exits after a run legitimately starts. All strategy,
quantity, risk, market-freshness and order checks remain. Version v8 requires
reviewed source hashes and fresh local arming, not reuse of old approval.

## Preserved recovery and next action

A user-operated read-only check at 11:48 HST established unchanged identity,
balance/history and two empty exposure reads. The existing zero-order resolver
wrote a separate proof and archived reservation bytes. Original plan, preflight,
journal, receipts and FINAL hashes were verified unchanged. The local manifest
was separately backed up byte-for-byte, then disarmed. No runtime database changed.

After the local calendar opens, obtain a fresh new-session read-only baseline,
review account history and re-arm only the identical previously approved bounded
Practice envelope with current source hashes, short expiry and user console
confirmation. Do not bypass failed setup reservations or blindly retry an order.
Long-wait setup failures retain evidence and may require operator reconciliation.

## Files and verification

Application: `MNQ-Pilot/pilot/practice_candidate.py`, `pilot/practice_policy.py`,
and new `tests/test_practice_start_approval.py` (last two also under MNQ-Pilot).
Documentation: this report, SESSION-HANDOFF.md, CURRENT_ARCHITECTURE.md and
MIGRATION_ROADMAP.md. No runtime evidence or private account identity is committed.

Nine offline startup tests pass: expiry boundaries/overlong approval, revocation,
source changes, expiry during credentials/each preflight/console consent,
closed-session rejection before credentials/reservation, and valid normal start.
Full Windows suite: **852 passed, 0 failed, 0 errored, 0 skipped**. UI unchanged;
last JavaScript result 40 passed. macOS untested. No authenticated v8 execution
was started during implementation.

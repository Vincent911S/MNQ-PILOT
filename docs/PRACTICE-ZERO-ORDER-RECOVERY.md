# Zero-order Practice restart — October 5, 2026 HST

The user requested another actual Practice run after the Windows checkpoint fix.
V6 adds the missing narrow account-history resolution path; it does not change
signals, risk, size, order transport, or partially filled/uncertain-order handling.

`practice_resolution` has no broker I/O. It accepts only a finalized execution
failure with zero entries/losses/trades/order IDs, empty recorded exposure,
unchanged starting/ending balance, and no journaled entry plan or mutation intent.
Plans, hash-chained journals, finals and raw receipts are verified first.

The supplied read-only preflight must be captured after the failure, within 15
minutes of recording the resolution, and in the same trading session. Exact
Practice account/name, contract and balance must agree. Both open-position/order
reads must be empty. Session history shapes/counts/identity digests must agree
with the original preflight; changed or cross-session history requires a separate
operator review and is not supported by this narrow path. No history completeness
claim beyond the existing bounded preflight is made.

The resolver writes a new exclusive `RESOLUTION.json` binding the original plan,
FINAL, journal head, preflight and reservation plus the fresh readback. Only then
does it archive the reservation unchanged as `resolved-reservation.json`. It
never overwrites the original FINAL, deletes a reservation, or marks a failed
run successful. A crash between proof and archive stays blocked for review.

Every retained-run read revalidates the proof and archived reservation. The
continuous account path includes the resolved zero-order run with its unchanged
balance and zero counters; it is not filtered out or reset. Descriptive reviews
count it as a reconciled failed run, separately from completed trading samples.
Subsequent execution still requires current source hashes, local approval,
unchanged provider baseline and explicit console confirmation. Resolution itself
does not arm the account or send orders.

Offline tests cover preservation, account-path continuity, intent refusal,
changed balance/exposure/history/account, stale/cross-session evidence, proof
tampering, wrong reservations and interruption before archival. Source changes:
`pilot/practice_resolution.py`, `practice_records.py`, `practice_policy.py` and
`tests/test_practice_resolution.py` under `MNQ-Pilot/`. Handoff, architecture and
roadmap record current verification/operational state. No runtime evidence is
published to Git; macOS remains untested.

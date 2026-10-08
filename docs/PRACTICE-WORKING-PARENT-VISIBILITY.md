# Working parent before history visibility

October 8, 2026 HST. The v14 overnight run reached a Channel10 short setup at
00:30. One 10-MNQ limit entry was sent and acknowledged. The planned entry was
31151.25, stop 31160.50 and target 31132.75; planned cost-inclusive risk 222.20.
This is an acknowledged order, not proof of a fill.

The first post-ack sequential read completed at 00:30:02: history orders and
trades were empty, positions were empty, and open orders contained exactly the
acknowledged, fully unfilled working parent with matching tag/side/size/price.
The history request began before the parent's reported creation timestamp.
The run halted with Parent absent; reconcile without resending.

The existing eight-second visibility guard handled empty snapshots and a full
position with matching native exits, but omitted this working-parent-only shape.
It therefore stopped at about 2.49 seconds after dispatch instead of waiting for
the next bounded read. Channel10 remains entry owner because the order outcome
is unresolved, correctly suppressing other candidates.

## v15 repair

Allow read-only initial visibility grace for exactly one working parent when its
ID, tag, side, full size, order type/status, limit/stop fields and zero-fill fields
match the acknowledged plan, with no positions or historical orders/trades.
The original eight-second deadline, anchored to dispatch, is unchanged. No
mutation permissions, fill claim, ownership release, resend or timeout extension.
After history catches up, normal validation and the original 15-second entry
expiry continue. Any mismatch or previously seen parent disappearing still halts.

The exact saved snapshot now returns read-only wait at 2.49 seconds and refuses
the same incomplete evidence at eight seconds. Synthetic tests cover subsequent
normal fill/close management, mismatched identity/geometry/fills, bounded expiry
and restoration of normal cancellation at the original 15-second deadline.

## Live recovery status

The saved FINAL is review_required, not reconciled flat: one attempt, no recorded
fill/closed trade. At that last read, the parent was working and no position was
visible. It may have filled or changed after shutdown. Automatic entry-expiry
handling and position management stopped with the executor; native attached
protection must not be assumed verified from the acknowledgement alone.

Read-only recovery launcher opened for local credentials; a new recovery report
is still required to establish current orders, positions, fills and balance.
Original reports/reservation remain preserved. Previous approval archived and
disarmed. No cancellation, replacement, resend, automatic restart or new order
was performed by this investigation/repair. Do not arm before reconciliation.

## Files and verification

Changed code: MNQ-Pilot/pilot/practice_visibility.py and practice_policy.py.
Tests: MNQ-Pilot/tests/test_practice_visibility.py. Documentation: this report and
docs/SESSION-HANDOFF.md. Source version v15; signals, geometry, risk limits and
other execution behavior unchanged. macOS and this new provider recovery path
remain unverified. Full Windows suite: 960 passed, zero failed/errored/skipped.
Frontend unchanged; no new JavaScript run was needed.

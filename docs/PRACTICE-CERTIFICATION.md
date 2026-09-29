# Practice integration and certification

Authorized September 28, 2026 after M6, starting from `381fb4f` on
`codex/practice-certification`. Astra Medium is required for execution and state
integrity. This phase is **IN PROGRESS / NOT CERTIFIED**. M7 is not started.

The user approved proceeding with Practice integration and verification. Before
the first order test, present the exact verified account/contract, quantity,
maximum test exposure, duration, stop/cleanup procedure and pass/fail criteria.
Order-test parameters have not yet been selected or approved. Do not start the
older `Start-Practice.cmd` runner or arm the new adapter as a shortcut.

## First provider check

`MNQ-Pilot/Check-Practice-ReadOnly.cmd` launches `pilot.practice_preflight` with
local credential entry and explicit account selection. The dedicated transport
blocks mutation endpoints at both dispatch and HTTP request boundaries, regardless
of inherited order-enable flags or a previously assigned Practice ID. It cannot
call verify_practice to enable writes. It does not import or launch PracticeSession.

The check requires an exact simulated, tradeable Practice identity; rejects
XFA/Express/Combine/Live/Funded names; identifies the active MNQ contract using
existing contract checks; reads open orders/positions twice and current-session
order/trade history. Failed/malformed/wrong-account/duplicate/oversized readback
fails closed. Changing balances, exposure, history activity or a read exceeding
30 seconds blocks a clean-start preflight. No cancellation or flatten is attempted.

A PASS means only that these bounded read-only checks passed. It explicitly sets
order_permission=false, certified=false and account_snapshot_complete=false.
Sequential REST observations do not prove an atomic account snapshot or complete
history. No risk floor, counters or executable RiskApproval are inferred from
balance/empty rows. Report data are restricted to selected account/contract,
counts, recognized field names and hashes of row IDs. Raw history/free-form
server responses and credentials are not saved. Timestamped reports are exclusive
new files under Git-ignored `MNQ-Pilot/reports/practice-certification/`.

Reviewed official provider references:
- [Order search](https://gateway.docs.projectx.com/docs/api-reference/order/order-search/)
- [Trade search](https://gateway.docs.projectx.com/docs/api-reference/trade/trade-search/)

Both accept account identity and start/end timestamp filters. Their documentation
does not establish atomic cross-endpoint snapshots. Preserve this limitation when
building normalized reconciliation; do not mark evidence complete by assumption.

## Remaining acceptance gates

1. User runs the read-only check with local credentials; inspect saved evidence.
2. Implement/test normalized real order/fill/protection readback and durable session
   ownership, including actual account risk baseline, without weakening guards.
3. Review a concrete bounded Practice order plan with the user before arming.
4. Verify acknowledgement versus fill, quantity/tag/contract attribution, native
   protection, cancellation/closure and terminal flat/no-working-order evidence.
5. Verify restart/reconnect without resend and unknown-outcome blocking. Simulate
   dangerous faults offline first; do not intentionally remove native protection.
6. Run full offline/CI checks, preserve evidence, update handoff and report actual
   results. No funded/live activation and no official-provider certification claim.


## Offline checkpoint

585 tests passed / 0 failed / 0 errored / 0 skipped on Windows Python 3.12.10,
including nine new read-only transport, account, scope, stale/changing state and
failure-path tests. Credentials are entered in the existing local login dialog;
the account ID is subsequently typed in the launcher console, not selected in a
second popup. Provider results and actual certification remain pending.


## First user-controlled attempt

The user reported: no eligible Practice account was returned; no order permission
was enabled. This is a blocked discovery result, not certification and not yet a
proven provider defect. The launcher now saves per-account rejection reason codes
without raw names/history/credentials. A repeat read-only run is pending to
separate missing fields, non-Practice accounts, permission flags and balance
issues. No account guard was relaxed. No orders have been authorized or sent.

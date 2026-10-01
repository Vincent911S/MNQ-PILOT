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


## Diagnostic result - September 28, 2026 HST

The ignored account-discovery report captured at 2026-09-29T02:29:49Z returned
three accounts. All have simulated=true and canTrade=true, valid IDs/balances,
and no prohibited class-name marker. Every account failed only
NAME_DOES_NOT_IDENTIFY_PRACTICE. Actual names were intentionally not retained.
The user is checking which returned identity is explicitly Practice in TopstepX.
Do not equate simulated with Practice, rename an account to bypass the guard, or
relax classification without verified identity and an approved bounded plan.

Topstep documents account nicknames across account types, so display names alone
are not authoritative class evidence:
https://help.topstep.com/en/articles/14434175-topstepx
Practice account activation/type must be confirmed using the user's platform:
https://help.topstep.com/en/articles/8284134-practice-account


## Account-type decision gate

The user explained that the returned accounts are breached/ineligible accounts
used for practice. Official Topstep documentation confirms that a breached
Trading Combine can remain usable for practice (distinct from an XFA, which is
closed on MLL breach):
https://help.topstep.com/en/articles/8284204-what-is-the-maximum-loss-limit

The existing execution authorization explicitly refuses Combines. Renaming an
account must not bypass that restriction. User choice is pending: dedicated
Practice account via the official add-on, or an explicitly approved separate
breached-Combine certification mode pinned to one exact verified account ID.
No Combine exception is implemented, no order envelope is approved, and no
orders were sent. Preserve all generic/funded/live restrictions. Do not infer
breach/type from simulated, canTrade, null labels or editable nicknames alone.


## Verified publication checkpoint

Code commit `0b84f2cd971911d902cf0e154f19d6c74aa04732` is pushed to the private
`origin/codex/practice-certification` branch. All four Windows/macOS Python
3.11/3.12 CI jobs pass **585 tests / 0 failures / 0 errors / 0 skips** on that
exact commit: https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36512853657
Local Windows results match. Subsequent documentation-only checkpoint records
the real account-discovery blocker and decision gate. No trading changes, orders,
merges, runtime-data publication or certification claim.


## Account-path decision resolved

The user selected the dedicated Practice-account path and reports creating the
account. Do not implement a breached-Combine exception or rename accounts to pass
the guard. Re-run the existing read-only launcher with local credentials and
select the new Practice ID in the console. Await fresh provider evidence before
preparing the bounded order-test envelope. The prior discovery report does not
cover this new account. No order submission or activation is authorized yet.


## Read-only naming compatibility - September 30, 2026 HST

A fresh discovery report returned four accounts, including the newly created
account; all failed only NAME_DOES_NOT_IDENTIFY_PRACTICE. The user supplied its
PRAC-V2 numeric name. The checker previously required the literal word practice,
so it stopped before the console ID-selection prompt.

Read-only discovery now recognizes the bounded PRAC-V2 numeric format (optional
numeric suffix), without accepting arbitrary PRAC substrings or prohibited class
labels. Exact account selection, simulated=true, canTrade=true and valid balance
remain required. This is user-reported naming compatibility, not provider-verified
account classification. Broker execution authorization is unchanged; a regression
test confirms it continues to reject this alias even with an order-enable flag.
No orders, runtime database changes, or certification claims result from this fix.

Changed files: MNQ-Pilot/pilot/practice_preflight.py,
MNQ-Pilot/tests/test_practice_preflight.py, docs/SESSION-HANDOFF.md and this report.
Three added regression tests cover the alias, invalid/prohibited names, and
unchanged execution authorization. Local Windows Python 3.12.10 offline suite:
588 passed / 0 failed / 0 errored / 0 skipped. CI for this change remains unverified.
Next: rerun the same read-only launcher, selecting the API ID shown beside the
new account rather than a numeric suffix inferred from its name. Preserve reports
locally and inspect the resulting contract/exposure evidence before integration.


## Read-only provider PASS - September 30, 2026, 15:38 HST

The local report preflight-20261001-013821-989db4bd.json records
READ_ONLY_PREFLIGHT_PASS in 3.785 seconds for the user-selected dedicated
Practice account and active MNQZ6 contract (tick size 0.25, tick value 0.50).
The account was simulated/tradeable with a stable balance. Both open-order and
position reads were empty; current-session order/trade history was empty.
No issues were reported. Exact account identity and balance remain in the ignored
local report; no credentials or runtime evidence are published.

This completes the initial bounded read-only provider check only. Order permission
remains false, certified remains false, and account_snapshot_complete remains
false. Empty responses do not validate nonempty fill/protection schemas or prove
history completeness. No broker orders, runtime DB changes or backup changes.

Next: normalized order/fill/protection readback and durable session ownership,
including an explicit risk baseline and account authorization. Astra Medium is
recommended for this execution/state-integrity work; await reasoning-level
confirmation before implementation. Present the concrete account/contract/size,
exposure and stop/cleanup envelope for approval before any order test. The
PRAC-V2 read-only alias has not changed the broker execution guard. No M7.

Code checkpoint 4037fb1: 588 local Windows tests passed, zero failures/errors/skips;
CI for that change remains unverified. This evidence update is documentation-only.

## Controlled smoke-test preparation

The user confirmed Astra Medium and requested a single Practice order test before
full integration. See [the concrete envelope](PRACTICE-SINGLE-ORDER-TEST.md).
Auto OCO Brackets setup and exact-envelope approval remain pending. The test
runner is not implemented/armed; no broker orders have been sent. This narrow
diagnostic does not authorize autonomous strategy execution or weaken its guards.


## Isolated runner prepared

Auto OCO mode is confirmed. The [bounded diagnostic](PRACTICE-SINGLE-ORDER-TEST.md)
is implemented, with default read-only preview and disabled local order approval.
Strict quote/trade, account, envelope, journal, readback and reconciliation checks
remain separate from strategy activation. Nonempty real-provider order evidence
and the actual order test are still pending; no certification claim is made.

## Real-provider price preview PASS - September 30, 2026, 16:08 HST

Inspected local ignored report smoke-preview-4f370459a6ad4010aed75c63d34e8862.json:
READ_ONLY_PREVIEW_PASS for the pinned dedicated Practice account and MNQZ6.
Bid/ask spread was two ticks; last trade was inside the spread. Provider quote
and trade observations were about 0.19 seconds old at report capture, with
approximately 0.157-second receipt delay. These are internally consistent API
observations, not independent cross-feed price verification or a fill test.
The fresh account/contract/calendar checks completed on this preview path.

Local manifest remains approved=false; report order_permission=false and
certified=false. No smoke account journal exists and no order was attempted.
The earlier local_manifest stops correspond to the unapproved execution path;
the read-only launcher succeeded. The first earlier quote/trade failure remains
unexplained because that run lacked detailed diagnostics; this successful run
demonstrates current connectivity, not proof that intermittent failures are fixed.
Next gate is explicit approval of the documented one-contract / 40-tick native
stop and target / 15-second entry expiry / 30-second hold-target envelope before
arming the isolated Test launcher. Never substitute the saved platform preset.

## Bounded order test approved - September 30, 2026 HST

The user explicitly approved the concrete single-order envelope: the pinned
Practice account, MNQZ6, buy one at a fresh-ask limit, native 40-tick stop and
40-tick target, 15-second entry expiry and 30-second holding target, no retries.
Fees/slippage and uncertain-response limitations were included in the approval.
The ignored local manifest is now approved=true; a separate local approval record
preserves the prior manifest and exact scope. No test reservation existed at
activation. No launcher was started or authenticated broker mutation made by the
assistant. Autonomous strategy execution remains disabled.

Next: user opens Test-Practice-Single-Order.cmd, enters credentials locally, and
confirms the exact console phrase. Keep the Practice account exclusive and Auto
OCO mode enabled; do not use the legacy autonomous Practice launcher. Inspect the
resulting persistent journal before any second test. Never delete/reset a journal
to bypass an uncertain outcome. Live test/fill/protection evidence remains pending.
Code remains 02b97de with 629 tests passing locally and all four offline CI jobs.

## Partial-quote live preview verified - September 30, 2026, 16:33 HST

The ignored smoke-preview-9e36d9049a494936b9506590796cc90c.json report passed for
the pinned Practice account and MNQZ6. Bid and ask carried different event and
receipt times; the older side was approximately 0.336 seconds old at capture.
Both sides and the real trade satisfied freshness and spread checks. This is
observed partial-update compatibility, not order/fill certification.

The prior blocked journal was audited: exactly one reserved event, no mutation
intent or acknowledgement. Its bytes matched the recorded SHA-256. It was renamed
to a unique ignored smoke-presend-reservation archive and verified byte-for-byte;
no evidence was deleted. A local review record preserves the archive and hash.
The unchanged user-approved envelope was restored to approved=true for another
user-controlled launch. No broker call was made during preparation. This is not
an automatic retry of a submitted/uncertain order: the prior run never dispatched.

Next: user runs Test-Practice-Single-Order.cmd with local credentials and the same
exact confirmation phrase. Inspect its result before any further attempt. One
MNQ buy limit, 40-tick native stop/target, 15-second entry expiry, 30-second holding
target; no widening, autonomous entries or mutation retry. Existing 634-test local
and four-platform CI results remain current; this checkpoint changes docs only.

## Order attempt rejected - September 30, 2026, 16:35-16:36 HST

The user-run test returned REVIEW_REQUIRED. Its preserved journal records one
Order/place mutation intent, then a ProjectXError; no mutation acknowledgement.
Three halt readbacks show the matching custom-tagged parent with broker status 5
(rejected), fillVolume=0 and filledPrice=null. All show zero trades, positions and
open orders; balance stayed at the preflight value. This confirms a rejected,
unfilled order and repeated flat observations for that attempt, not certification.
No cancellation, closure, duplicate entry or automatic retry occurred.

The exact broker rejection reason was not retained: the current diagnostic saves
exception type only, and history normalization lacks a rejection-reason field.
Do not assume the cause was bracket mode, risk settings, price or API entitlement.
The user has been asked to inspect the rejected order's reason in TopstepX after
the API test ended. Exact account/order identity remains in local ignored evidence.
The journal must stay in place. Local approved=false was restored and the prior
manifest preserved. Do not archive/reset the submitted-attempt reservation or
retry until the cause is reviewed and another test is explicitly authorized.
No code changes, strategy changes or runtime DB changes. Existing offline result
is 634 tests passed locally and all four Windows/macOS CI jobs. Phase NOT CERTIFIED.

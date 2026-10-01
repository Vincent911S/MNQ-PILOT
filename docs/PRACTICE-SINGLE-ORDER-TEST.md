# Bounded Practice single-order test

Prepared September 30, 2026 HST. Status: IMPLEMENTED OFFLINE; order approval pending.
This is a broker integration smoke test, not a strategy signal or strategy test.
The user confirmed Astra Medium for preparation. Existing strategy, risk policy,
production configuration and autonomous execution remain unchanged.

## Scope and authorization

Use only the dedicated Practice account selected in the preserved local preflight
report preflight-20261001-013821-989db4bd.json. The exact API ID and account name
must match the locally approved manifest and a fresh provider response. Do not
publish the account manifest. The read-only PRAC-V2 alias is not order authority.
No generic relaxation of ProjectX.verify_practice is authorized by this plan.

Contract: MNQZ6 / CON.F.US.MNQ.Z26, only if still the unique active MNQ contract.
Require tick size 0.25 and tick value USD 0.50. Abort on a rollover or mismatch.
Maximum position: one long contract. Exactly one entry attempt; no reversal,
scale-in, replacement entry, modification, trailing logic or automatic retry.
The user must approve the concrete envelope below before any authenticated write.

## Proposed envelope

- Fresh synchronized bid/ask and trade observations for the exact contract,
  provider and receipt age at most two seconds, no future timestamps beyond
  one second clock tolerance. Require positive, finite, tick-aligned prices;
  bid <= ask; spread at most four ticks. Reject inconsistent stream epochs.
- Confirm active session and applicable holiday/early-close schedule before
  arming; do not enter during maintenance, a closed session or within ten minutes
  of a scheduled close. Do not change the bot's configured trading window.
  Any test outside that window is a separately approved diagnostic action only.
- Buy one using a limit price equal to the fresh best ask. No market entry or
  chasing. A fill below that limit is permitted price improvement. A fill above
  it, quantity other than one, wrong account/contract/side, or off-tick price fails.
- Attach native stop-loss 40 ticks (10 points; USD 20 nominal price risk) and
  take-profit 40 ticks (10 points; USD 20 gross reward). Verify their actual
  prices relative to the broker-reported fill; do not assume attachment succeeded.
  Fees and stop/cleanup slippage are additional. USD 20 is NOT a guaranteed loss cap.
- Entry expiry target: 15 seconds after dispatch. If still working, cancel the
  identified parent once and reconcile a possible cancel/fill race.
- Holding-time target: 30 seconds from first confirmed fill; allow the native
  stop/target to finish earlier. Otherwise request contract closure once after
  confirming the parent is terminal and exposure is the expected single contract.
- Missing/incorrect native protection, stale/disconnected data, operator stop,
  mismatched evidence or unexpected exposure ends normal test processing. If
  uniquely attributable exposure can be reconciled, take the approved cleanup
  path. Never issue blind compensating orders against unknown state.
- API round trips can exceed target timeouts. On uncertain cancel/close/place,
  retain native protection, perform read-only reconciliation, never resend the
  mutation. Alert the operator for manual TopstepX reconciliation if still unknown.
  Do not describe this path as guaranteed flat or time-bounded exposure.

## Required platform setup

TopstepX Settings > Risk Settings must use Auto OCO Brackets for the selected
Practice account. ProjectX documents that Position Brackets rejects attached
stopLossBracket/takeProfitBracket objects, potentially returning an order ID for
the rejected order. Never infer acceptance/fill from an order ID alone. Do not
remove the brackets to get an order accepted. Confirm this setting before the
API session because the user's browser/API sessions cannot coexist reliably.

## Deterministic runner requirements before arming

The existing Start-Practice.cmd launches autonomous strategy execution and must
not be used for this test. The M5 adapter expects a genuine deterministic strategy
risk approval; do not manufacture a signal to force a smoke test through it.
A separate explicitly approved diagnostic adapter must enforce this envelope,
reuse ProjectX transport and existing durable-intent primitives where compatible,
and remain inaccessible from UI, research and LLM order calls.

Persist an exclusive per-account test reservation and intended payload/tag before
sending. A restarted runner must reconcile rather than create a new test or resend.
Flush durable mutation intent before every cancel/close as well. Use a separate
ignored evidence store; never overwrite runtime databases or prior reports.
Refuse preexisting orders, positions, session activity, an unresolved prior test,
changed identity or concurrent ownership. Fresh reads must precede submission.

Normalize nonempty order, position and trade evidence with strict account,
contract, side, size, ID, timestamp, status and price validation. Correlate the
parent by its unique tag and broker ID. Attribute native children using available
provider evidence and exclusive-account context; label any inferred association.
An unproven association blocks acceptance. Limit request volume, bound reads,
and treat missing records as unknown rather than proof of rejection or closure.

Keep protective orders while a position may exist. Cancel only the known entry
before flattening; retain native protection until positive flat/terminal-exit
evidence. After confirmed flat, cancel surviving known test exits once and verify
no remaining orders. A triggered-exit versus close race requires reconciliation,
not another close call. Any wrong-sized/reversed position is a failed test and
requires operator review. Never proceed to a second entry automatically.

## Evidence and pass/fail

Save local sanitized quote/trade receipts, requested limit/bracket distances,
order acknowledgement and terminal readback, actual entry/exit fills, protection
readback, signed position, fees/P&L and final account observations. Compare order
filledPrice, position averagePrice while open, and trade prices/quantities.
Calculate gross P&L from confirmed fills at USD 2 per point per contract and
compare provider P&L/fees/balance once settled; missing or differently scoped
values remain unresolved, never replaced with zero. Quote versus execution-price
movement is measured with timestamps, not required to be identical.

PASS requires one confirmed entry, verified native protection (or retained
lifecycle evidence if exits trigger before polling), reconciled exit fills and
P&L, and two consistent final flat/no-working-order reads with terminal order
history. This is single-test evidence, not complete history or atomic snapshots.
A clean unfilled/cancelled entry is INCONCLUSIVE for fill certification. Rejection,
missing protection, inconsistent numbers, unexpected exposure, missing evidence
or uncertain cleanup is NOT PASS. No retry or second test without explicit review.

Offline tests must cover rejected orders with IDs, stale/wrong quotes, account
mismatch, duplicate start/restart, fill/cancel races, missing protection, uncertain
writes, immediate exits, mismatched fills/P&L and retained protection. Report local
and CI results separately. The runner is implemented; actual broker lifecycle validation remains pending.

## Provider references

- https://gateway.docs.projectx.com/docs/api-reference/order/order-place/
- https://gateway.docs.projectx.com/docs/api-reference/order/order-search/
- https://gateway.docs.projectx.com/docs/api-reference/positions/close-positions/
- https://gateway.docs.projectx.com/docs/realtime/


## Implemented diagnostic (September 30)

The user confirmed Auto OCO Brackets with a screenshot. The saved platform preset
is not used by the explicit API bracket payload. Existing production modules,
strategy rules, risk configuration and generic Practice authorization are unchanged.

- `MNQ-Pilot/Check-Practice-Single-Order.cmd` is read-only: pinned account/contract,
  calendar and fresh quote/trade preview. It saves a local preview or blocked report.
- `MNQ-Pilot/Test-Practice-Single-Order.cmd` also requires an approved local manifest
  plus the exact per-run console phrase. The local manifest is currently unapproved.
  Do not run this launcher until the concrete envelope is approved in the chat.
- `pilot/practice_smoke.py` owns the fixed envelope, one-use HTTP permissions,
  exclusive append-only/fsynced account journal and bounded observation/cleanup.
- `pilot/practice_smoke_feed.py` uses one acknowledged quote/trade connection;
  faults latch and never reconnect silently. Pre-ack data cannot arm the test.
- `pilot/practice_smoke_readback.py` validates provider rows and compares fills,
  actual fees/P&L and balance. Missing financial fields remain unknown.

The local manifest and all reports/journals live under ignored
`MNQ-Pilot/reports/practice-certification/`. Account/name are pinned from the
successful preflight, not inferred from an editable name or the simulated flag.
A generic PRAC-V2 broker permission was not introduced. The original strategy
adapter remains disabled/unwired. There is no strategy signal fabricated for this
diagnostic. Existing IntentStore requires strategy-specific plans, so the test
uses a separate exclusive journal and reuses its identity/time validators.

A journal blocks all subsequent runs, including after clean completion or a crash
before sending. The runner never deletes/resets it; review is mandatory before any
second test. Cross-process reservation applies to this diagnostic, not to arbitrary
other applications. The operator must reserve the account exclusively and stop
manual/copy-trading/other runner activity. Native child attribution is explicitly
inferred from the exclusive initially empty account plus side, size and exact
prices; the API schema does not provide parent-link proof. A single-test PASS is
not global broker certification or a claim of authoritative native linkage.

If the ask moves before the final HTTP send check, the entry is refused rather
than chased. API delays can exceed timeout targets. An exception/interrupt or
uncertain mutation halts writes, preserves protection and attempts only three
read-only observations before requesting operator inspection. Ctrl+C is therefore
not a guaranteed flatten button. The successful timeout path closes a reconciled
single position once; contradictory/malformed evidence is never used for a blind
compensating order. A round trip that finishes before protection can be observed
requires review. No automatic second entry, reconnect test, or restart-resend.

The calendar gate reuses the evidence-backed coverage calendar, fails closed on
unknown holiday/expiry dates, and excludes the final ten minutes of an interval.
This is diagnostic-session authorization, not a modification of strategy hours;
operator calendar/news review is also required by console consent.


## Verification and changed files

Windows Python 3.12.10: 629 passed / 0 failed / 0 errored / 0 skipped, including
41 new tests. Tests use fake broker transports/temporary journals; no authenticated
order call was made. All four Windows/macOS Python 3.11/3.12 CI jobs passed on 02b97de. User's initial read-only
market preview stopped at quote/trade validation. Safe field-presence, numerical,
timestamp and subscription diagnostics now distinguish that failure; repeat live
preview evidence is pending. Do not arm on the basis of offline tests alone.

Changed files:
- MNQ-Pilot/Check-Practice-Single-Order.cmd
- MNQ-Pilot/Test-Practice-Single-Order.cmd
- MNQ-Pilot/pilot/practice_smoke.py
- MNQ-Pilot/pilot/practice_smoke_feed.py
- MNQ-Pilot/pilot/practice_smoke_readback.py
- MNQ-Pilot/tests/test_practice_smoke.py
- MNQ-Pilot/tests/test_practice_smoke_readback.py
- docs/PRACTICE-SINGLE-ORDER-TEST.md
- docs/PRACTICE-CERTIFICATION.md
- docs/CURRENT_ARCHITECTURE.md
- docs/MIGRATION_ROADMAP.md
- docs/SESSION-HANDOFF.md

## Verified offline publication

Implementation commit `02b97dee68e77752559dcb1a5732c3ffddcf5b0e` is published on
`origin/codex/practice-certification` in the verified private repository.
All four Windows/macOS Python 3.11/3.12 CI jobs passed 629 tests each, with zero
failures/errors/skips: https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36804059759
Local Windows results match. This confirms offline portability only, not real
macOS broker access or actual order certification. No merge or runtime-data push.
The repeat read-only price preview remains pending; local approval is still false.

## Partial quote fix - September 30, 2026 HST

The approved order attempt stopped during market quote/trade startup, before any
mutation intent. Its preserved account journal contains only the reserved event.
The saved blocked report shows an ask-only GatewayQuote patch: bestAsk present,
bestBid absent. The diagnostic incorrectly treated every quote as a full bid/ask
snapshot, causing Invalid MNQ price. No broker order was sent by that attempt.

The diagnostic now accumulates bid and ask independently within the single
acknowledged connection. Missing fields retain their previous values AND original
provider/receipt timestamps; unrelated quote fields refresh neither side. Both
sides and an actual trade must still satisfy the two-second freshness bound.
Explicit null/zero/off-tick values, per-side timestamp regression, future data,
wrong identity, crossed/wide markets and feed faults still prevent entry. Updates
are validated before either side changes. Evidence includes separate side times;
aggregate quote timestamps conservatively reflect the older side.

Five new regression tests cover the observed partial startup and stale/invalid
cases. Full local Windows Python 3.12.10 suite: 634 passed / 0 failed / 0 errored /
0 skipped. All four Windows/macOS Python 3.11/3.12 CI jobs passed 634 tests each on
`2e3ca10`, with zero failures/errors/skips:
https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36805960666 No strategy, risk, order or production-feed
code changed. Files changed: MNQ-Pilot/pilot/practice_smoke_feed.py,
MNQ-Pilot/tests/test_practice_smoke.py, docs/SESSION-HANDOFF.md and
 docs/PRACTICE-SINGLE-ORDER-TEST.md.

The user-approved envelope is unchanged, but the local manifest has been set to
approved=false during verification (prior manifest separately preserved). The
reserved journal is untouched and continues to block the Test launcher. A new
read-only Check preview is requested. After successful verification, reconcile
and preserve/archive the proven pre-send reservation before preparing another
user-controlled attempt; do not silently delete it or reset uncertain outcomes.
No authenticated order test or certification is claimed.

## Broker stop-offset correction - September 30, 2026 HST

The user supplied the rejected order's provider reason: "Invalid stop loss ticks
(40). Ticks should be less than zero when longing." This identifies a signed
stop-offset serialization defect in the diagnostic and the shared ProjectX
bracket adapter. It does not indicate an account, feed or strategy-signal defect.

The diagnostic long bracket now sends stopLossBracket.ticks=-40 and
 takeProfitBracket.ticks=+40. Shared ProjectX.bracket serializes the stop as
-side * absolute_stop_ticks: negative below a long entry, positive above a short
entry. Existing geometry validation still uses positive distances. Target offsets
are unchanged; no claim of live short-side or target certification is made.
The official order-place reference describes integer ticks without specifying the
long-stop sign; the reported broker rejection is the direct evidence for this fix:
https://gateway.docs.projectx.com/docs/api-reference/order/order-place/

Files changed: MNQ-Pilot/pilot/practice_smoke.py, MNQ-Pilot/pilot/projectx.py,
MNQ-Pilot/tests/test_practice_smoke.py, MNQ-Pilot/tests/test_core.py,
docs/SESSION-HANDOFF.md and docs/PRACTICE-SINGLE-ORDER-TEST.md. Tests cover the
correct long distance/sign, rejection of the old positive diagnostic stop before
transport, and unchanged short-stop direction. The old test expectation encoded
the faulty unsigned long stop and has been corrected.

Order payload serialization changed; intended stop/target prices, strategy, risk
limits, position sizing and autonomous activation did not. No broker call or retry
was made. Local approval remains false and the rejected-order journal is preserved
in place. The existing current-session activity check and persistent reservation
continue to block another test; do not clear these simply to retry. Real fill and
native-protection certification remain pending. Full local Windows Python 3.12.10 suite: 637 passed / 0 failed / 0 errored /
0 skipped. All four Windows/macOS Python 3.11/3.12 CI jobs also passed 637 tests
on correction commit 16bb1ea:
https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36806897100

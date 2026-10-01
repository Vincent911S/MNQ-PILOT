# Bounded Practice single-order test

Prepared September 30, 2026 HST. Status: PROPOSED; no order authorization armed.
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
and CI results separately. This document does not claim the runner exists yet.

## Provider references

- https://gateway.docs.projectx.com/docs/api-reference/order/order-place/
- https://gateway.docs.projectx.com/docs/api-reference/order/order-search/
- https://gateway.docs.projectx.com/docs/api-reference/positions/close-positions/
- https://gateway.docs.projectx.com/docs/realtime/

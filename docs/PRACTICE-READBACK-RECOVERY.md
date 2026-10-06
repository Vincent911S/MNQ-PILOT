# Practice readback diagnostics and interrupted-trade reconciliation

October 5, 2026 HST. Scope: the interrupted three-candidate Practice execution
and the user's request to resolve its readback failure and reconcile its trade.
No new strategy, funded/live activation, or architecture phase.

## Confirmed findings

An EMA entry was durably recorded and acknowledged. The next asynchronous
account read raised ValueError; the worker retained only its class. This was a
confirmed diagnostic defect. The failed provider response was not retained,
so the precise field and underlying provider failure remain unknown. A later
read-only recovery check passed all normalizers and confirmed an open position,
filled parent and two working native exits. Provider updates around the original
failure make transitional state a hypothesis, not an established root cause.

The user confirmed manually changing the stop. Automatic management remains
halted. That altered protection must not be adopted as an unchanged strategy
trade or silently overwritten.

## Changes

- `pilot/practice_readback_diagnostics.py`: shared bounded sanitizer and typed
  local validation exception. Unknown fields/strings and provider exception
  prose are not retained.
- `pilot/practice_smoke.py`: distinguish response, normalization, timestamp,
  account-identity and duration validation stages. Validation criteria remain
  unchanged; no null-to-zero conversion or retry was added.
- `pilot/practice_readback.py` and `pilot/practice_candidate.py`: carry diagnostics
  across the worker boundary and durably journal `broker_readback_failed` before
  the existing fail-closed halt. Transport exceptions remain class-only.
- `pilot/practice_recovery_check.py`: reuse the sanitizer without changing its
  read-only two-round collection procedure.
- `pilot/practice_trade_resolution.py`: offline append-only reconciliation for
  one acknowledged, manually intervened entry with uniquely matching native
  bracket evidence. Requires two matching complete flat readbacks, terminal
  orders, coherent full fills, pinned fees, exact balance reconciliation and
  fresh same-session evidence. Other/partial/ambiguous cases remain blocked.
- `pilot/practice_resolution.py`: dispatch the separate version-2 proof validator;
  existing zero-order rules remain intact.
- `pilot/practice_policy.py`: carry a verified manual resolution's actual net,
  entry and loss count into the continuous account limits. Do not reset history.
- `pilot/practice_records.py`: identify manual resolutions separately from zero-
  order resolutions and exclude them from automatic-strategy performance.
- `tests/test_practice_readback.py` and
  `tests/test_practice_trade_resolution.py`: diagnostics/redaction, fail-closed
  lifecycle, accounting, evidence corruption and interrupted-release coverage.

Original plan, FINAL, receipts and hash-chain journal stay byte-identical.
RESOLUTION.json embeds the checked recovery evidence and outcome, linked to the
original digests. Its validator recomputes the result on subsequent reads.
The reservation is archived unchanged only after durable proof. A crash between
proof writing and reservation archival remains blocked; never overwrite/retry.
This does not re-arm execution or certify automatic trade management.

## Verification and remaining provider gate

- Windows: 901 Python tests passed, 0 failed, 0 errored, 0 skipped.
- JavaScript: 43 passed, 0 failed, 0 skipped.
- Practice-focused subset: 220 passed.
- macOS not run for this change.
- Tests use synthetic broker snapshots and temporary records, never broker orders.
- A fresh read-only recovery launcher was opened for the user. At this checkpoint,
  no new recovery report has arrived. The last actual observation was open;
  no real trade resolution or reservation release has been performed.

Next: finish the local read-only recovery check. Inspect fresh orders, fills,
position and balances, then apply the resolver only if every criterion passes.
If exposure or working orders remain, preserve them and the reservation; do not
resume automatic entries. Preserve manual-intervention attribution even if the
trade is profitable. A later new execution needs fresh preflights, matching
source hashes and local approval. The old armed manifest no longer matches code.

Underlying readback failure status: diagnostic loss fixed, provider trigger
unconfirmed. No relaxed validator or speculative transient retry is presented as
a fix. New evidence must identify the actual field before changing its semantics.

## Interrupted Practice trade reconciled - October 05, 2026, 20:07 HST

Fresh read-only recovery completed two matching rounds: parent entry and native
target fully filled, sibling stop terminal/cancelled, no position and no working
orders. All eight collection validations passed and four balance observations
agreed. Full fill, pinned fee/commission and account-balance reconciliation passed.

Applied the tested offline manual-trade resolver. Its append-only local proof
preserves the original plan, FINAL, hash-chain journal and receipts; their byte
hashes were verified unchanged. The original account reservation was archived
unchanged after durable proof. Subsequent retained-evidence validation and
continuous account-path reconstruction passed, carrying the actual net result,
one entry and zero losses into session limits. Private evidence stays ignored.

The user-confirmed manual stop change remains labeled manual_intervention and
excluded from automatic-strategy performance. Target fill does not certify the
halted runner's ongoing management or hold-time behavior. Original readback
trigger remains unconfirmed; diagnostic loss is fixed, strict validation retained.

No broker orders were placed, modified, cancelled or closed by this recovery.
No execution was restarted or re-armed. Before another Practice run: fresh normal
preflights and preview, matching source hashes and local console consent; retain
all existing shared account limits and the reconciled profit/entry counts.
This supersedes the pending-recovery status in the earlier checkpoint below.
Last code verification remains 901 Python / 43 JS passed, no failures/errors/skips;
this follow-up changed documentation and ignored reconciliation evidence only.
macOS was not tested. No new architecture phase started.


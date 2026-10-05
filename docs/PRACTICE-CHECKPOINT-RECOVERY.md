# Practice checkpoint recovery — October 5, 2026 HST

Branch: `codex/practice-strategy-desk`. Starting commit: `1e29cf7`.
Scope: local file publication and failure diagnostics only. No changes to
signals, sizing, risk limits, broker mutation retries or native protection.

## Preserved run and diagnosis

User-operated execution run `practice-run-20261005T100105Z-913bcb6f` used v4.
It stopped at 00:39:08 HST with `PermissionError`, after 18,430 trade receipts
and 712 account readbacks. There were zero candidate signals, mutation intents,
orders or trades. Last readback showed no position/working orders; recorded
balance was unchanged. The original FINAL remains `review_required`, and the
account reservation remains retained. These observations do not replace a fresh
provider check before any subsequent execution.

Integrity-verified replay against unchanged source produced 37 completed minutes:
15 warmup minutes and 22 feature-eligible minutes, with zero qualifying short
signals. One close exceeded the upper band but did not meet the complete short
entry condition. Missing fills were not broker rejection or liquidity evidence.

The final equity observation immediately preceded the failure inside the
publication path. The old handler logged only the exception type, so it cannot
prove the exact OS error code, file or locking process in that historical run.
In a separate temporary folder, a real Windows `CreateFileW` read handle without
delete sharing made the original atomic `status.json` replacement raise
`PermissionError`, WinError 5 / errno 13. Closing the handle restored publication.
This reproduces the mechanism, not the identity of the historical lock holder.
Dashboard readers, sync and security software are possibilities, not findings.

## Fix in v5

- `checkpoint` writes one exclusive, uniquely named temporary file beside its
  destination, flushes and fsyncs it, then atomically replaces the destination.
- Only replacement errors that are `PermissionError` with Windows code 5, 32 or
  33 receive bounded retries: 10, 20 and 40 milliseconds, four attempts total.
  The 70-millisecond sleep budget is below the existing two-second market gate;
  freshness checks remain unchanged. OS scheduling/I/O time is not a guaranteed
  wall-clock bound. A persistent ACL denial still fails after the short budget.
- No retries of write/fsync failures, other OS errors, non-Windows permission
  errors, append-only journals, mutation intents or broker requests were added.
- Failed replacement leaves the previous complete snapshot intact and retains
  failed staging for diagnosis. Subsequent writes do not overwrite that staging.
- Sanitized diagnostics identify the operation, checkpoint artifact, errno,
  Windows error and attempt count. Other local I/O failures record the application
  function/line. No raw OS/provider text, payloads, frame locals or full paths
  are included in diagnostics.
- Initial publication is inside the runner's protected lifecycle. A persistent
  final status-file failure no longer prevents a separate immutable FINAL when
  its destination remains writable. That final is `review_required`, never a
  successful completion; the reservation remains. Journal/final storage failures
  still propagate and cannot be treated as successful persistence.

The dashboard already prefers immutable FINAL over status.json and requires no
frontend change. Persistent storage failure still stops execution rather than
running without trustworthy records. This fix does not automate partial-fill
recovery, release failed-run reservations, or certify short-side broker brackets.

## Verification and continuation

Offline tests include real Windows reader locks, recovery after release,
persistent locks, bounded retry counts, old-snapshot preservation, unique staging,
no write/fsync/journal retry, sanitized diagnostics, immutable failure finals,
reservation retention and zero broker mutations. Independent execution review
found no remaining concrete blocker. Full suite results are in SESSION-HANDOFF.md.
macOS was not run; the two OS-specific sharing tests are skipped on other systems.

The local manifest was disarmed and backed up byte-for-byte. Old approval,
runtime evidence and reservation remain preserved. No authenticated check or
order run was launched for this fix. Next: explicitly reconcile the preserved
zero-order failed run with a fresh read-only provider baseline, record that
resolution without rewriting the original FINAL or bypassing account history,
then obtain a current local arming record for a user-operated run. Existing code
intentionally refuses another execution while that failed run remains unresolved.

Files: `MNQ-Pilot/pilot/practice_records.py`, `practice_candidate.py`,
`practice_policy.py`; `MNQ-Pilot/tests/test_practice_checkpoint.py`; this report,
`SESSION-HANDOFF.md`, `CURRENT_ARCHITECTURE.md`, and `MIGRATION_ROADMAP.md`.

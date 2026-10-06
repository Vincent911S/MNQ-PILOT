# Practice provider startup block and recovery

October 6, 2026 HST. The overnight execution launch blocked at 02:12 with
ProjectXError. Its journal contains only plan/blocked, receipts are empty, and
there is no preflight or FINAL artifact. No order was attempted. The old
diagnostic stored only the exception class, so the original provider failure
cannot be identified retrospectively. Do not label it a credential error or a
fixed transport defect without evidence.

## Changes

Read-only ProjectX HTTP/network failures and authentication rejections now carry
fixed stage/endpoint/reason labels and bounded numeric codes. Practice journals
filter these through an allowlist; raw provider prose, tokens and credentials
are never included. Authentication code interpretation retains the existing
mapping. Mutation network failures remain uncertain, without automatic retry.

The recovery checker retains sanitized blocked-check diagnostics and per-request
diagnostics, including failed checks that previously produced only a console
exception class. It remains read-only, with two sequential evidence rounds.

Version-6 offline resolution handles only an explicitly classified ProjectXError
startup before completed preflight. It requires plan/blocked-only hash-verified
events, matching blocked diagnostic, empty receipts, no preflight/FINAL, fresh
same-session two-round empty broker evidence, four equal balance observations,
prior account continuity and the exact retained reservation. It writes a proof
before archiving reservation bytes. Original artifacts remain unchanged. Existing
version-4 expiry proofs retain their separate classification and checks.

## Actual recovery

The 02:21 HST read-only check completed in about seven seconds. All eight endpoint
validations passed; both rounds showed no orders/trades since the failed launch,
no positions and no working orders. Four balances agreed with the prior account
path. Authentication/provider reads succeeded on this attempt; this does not
prove the cause of the earlier failure.

The version-6 resolution was applied and original run files verified byte-for-byte
unchanged. Three daily attempts, one loss and cumulative net +455.60 remain
counted. No orders were sent and no counters were reset. The old overnight
approval was archived and disarmed. The fresh updated-code preview passed at
02:25 HST: 90 seeded minutes, 19 account readbacks, 1,064 recorded receipts,
fresh prices, unchanged balance, flat exposure and no feed fault. Final reason
was the expected DURATION_LIMIT; no order was attempted. Exact source hashes
and broker baseline were re-reviewed; bounded startup approval expires at
02:55:56 HST. After local credentials/confirmation and fresh preflights, execution
was verified running/observing at 02:28 HST: 90 minutes seeded, all three
candidates history-ready, no feed fault, entry permission enabled and no entry
owner. This establishes startup only, not a completed managed broker trade.

## Verification and remaining gate

945 Windows Python tests passed; zero failed, errored or skipped. The Practice
subset passed 264 tests. Tests cover sanitized authentication/HTTP/network
diagnostics, failed recovery persistence, mutation uncertainty without retry,
the distinct provider proof, original-file preservation, account carry and
refusal of stale, changed, nonempty or ambiguous recovery evidence. Frontend
unchanged; last JavaScript result is 47 passed. macOS was not tested here.

Trading signals, sizing, stop/target geometry, order serialization and approved
limits are unchanged. Continuous post-fix provider trade management remains
unverified. The original startup cause is unresolved; retain diagnostics if it
recurs. No new architecture phase or funded/live activation.

Changed files:

- MNQ-Pilot/pilot/projectx.py
- MNQ-Pilot/pilot/projectx_rejection.py
- MNQ-Pilot/pilot/practice_records.py
- MNQ-Pilot/pilot/practice_recovery_check.py
- MNQ-Pilot/pilot/practice_setup_resolution.py
- MNQ-Pilot/pilot/practice_resolution.py
- MNQ-Pilot/pilot/practice_policy.py
- MNQ-Pilot/tests/test_practice_provider_diagnostics.py
- MNQ-Pilot/tests/test_practice_setup_resolution.py
- docs/SESSION-HANDOFF.md
- docs/PRACTICE-OVERNIGHT-PROFILE.md
- this report

Runtime reports, account identifiers and approval artifacts remain local and
ignored. The separate user-approved CI change is documented in
[CI-MANUAL-ONLY.md](CI-MANUAL-ONLY.md); local passes are not cloud/macOS passes.

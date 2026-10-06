# Signed short targets and rejected-entry recovery

October 5, 2026 HST. The user supplied the broker's rejection explanation:
"Invalid take profit ticks (28). Ticks should be less than zero when going short."
The retained short Order/place intent used +28. This establishes the request
serialization defect; it is separate from the earlier unconfirmed post-fill
ValueError. A prior successful long order did not validate the short target sign.

## Corrected behavior

Practice policy v11 serializes stop offset as -direction * stop distance and
target offset as direction * target distance (direction +1 long / -1 short).
Internal strategy distances, target prices, ATR geometry, reward/risk, sizing and
account limits are unchanged. The candidate transport derives magnitudes then
compares the complete expected signed payload, refusing an opposite-sign target
before any order intent. The shared ProjectX Practice bracket helper contained
the same defect and is corrected consistently. No additional broker path is
activated. The one-contract long smoke payload is unchanged.

ProjectX rejection exceptions now carry bounded numeric error code/order identity
and an allowlisted local reason. Raw provider prose, unknown strings and secrets
are not recorded. Candidate mutation failures are durably journaled without a
retry; known rejection classifications can appear in the halt reason. HTTP and
uncertain transport behavior retain their existing fail-closed semantics.

## Rejected attempt reconciliation

The fresh read-only report established two identical rejected parents (status 5),
zero fill quantity, no fills/positions/working orders and four identical unchanged
balances. A separate version-3 proof now handles exactly one such owned rejected
entry; it cannot resolve an absent, working, filled, partial or mismatched order.
It reuses the manual resolver's strict two-round/freshness/account checks and
durable proof-before-archive sequence. It is not the zero-intent resolver.

The actual rejected attempt was resolved against the fresh report. Original
plan, FINAL, journal and receipt hashes stayed unchanged; reservation bytes were
archived only after durable verified proof. No broker mutation was made. The
failed dispatch consumed an attempt in the transport before rejection; that
attempt now carries across restart instead of silently regaining a slot.
One earlier filled entry plus this attempt uses two of three daily slots, leaving
one further attempt. It contributes no P&L, fill count, win or strategy result.
Existing manual-trade profit/account history remains intact.

Historical v10 intents/proofs continue to validate under their original target
wire format; they are not rewritten to pretend the fix existed in the past.
The dashboard records rejected-entry resolution separately. It preserves the
original halted-run status, and execution stays disabled pending normal restart.

## Verification and boundaries

Windows full suite: 913 passed, 0 failed, 0 errored, 0 skipped.
Practice subset: 232 passed. JavaScript: 45 passed, 0 failed/skipped.
Tests cover long/short directions across all frozen candidates, wrong-sign
refusal, shared bracket behavior, redaction, no mutation retry, legacy evidence,
rejected-order ownership, changed/fill/nonterminal evidence, interrupted archive
release and tamper detection. An older core test encoded the incorrect positive
short target; its expectation was corrected to the observed provider rule.
macOS not run. Corrected short broker acceptance/fill remains unverified until a
new locally confirmed Practice execution; do not equate unit tests with fills.

No strategy, risk limit, stop distance, target distance or live/funded activation
changed. Only the malformed wire offset, failure diagnostics and offline outcome
reconciliation changed. All runtime reports, approval manifests and account/order
identifiers remain outside Git. The earlier post-fill readback trigger is still
unconfirmed and remains instrumented/fail-closed.

Files changed: pilot/practice_policy.py, pilot/practice_candidate_client.py,
pilot/practice_candidate.py, pilot/projectx.py, pilot/projectx_rejection.py,
pilot/practice_rejected_resolution.py, pilot/practice_trade_resolution.py,
pilot/practice_resolution.py, pilot/practice_records.py, pilot/practice_desk.py;
tests/test_core.py, tests/test_practice_candidate.py, tests/test_practice_team.py,
tests/test_practice_short_targets.py; this report, SESSION-HANDOFF.md,
CURRENT_ARCHITECTURE.md and MIGRATION_ROADMAP.md. Application/test paths are
relative to MNQ-Pilot; documentation paths are relative to docs.

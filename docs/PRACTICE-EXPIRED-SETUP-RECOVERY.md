# Expired Practice startup recovery

October 6, 2026 HST.

The execution launcher passed its initial approval check, then waited for local
credentials beyond the approval expiry. The post-credential check correctly
blocked execution before preflight. Its account reservation remained, with a
plan and blocked journal entry but no FINAL. Existing resolution paths require
a finalized run or broker order; they cannot resolve this preflight-free case.

A narrow version-4 offline proof now resolves only an expiry diagnostic with
exactly plan/blocked journal events, no preflight/FINAL, empty receipts and no
order activity. It requires two matching fresh same-session readback rounds,
eight successful collection validations, four matching balances, empty order,
trade and position collections, and continuity with prior account evidence.
It writes durable proof before archiving the reservation unchanged. Original
evidence is preserved; no FINAL, fill or historical broker balance is fabricated.
Missing, changed, stale, nonempty or ambiguous evidence keeps execution blocked.
A startup that reached preflight must use a different recovery path.

The resolved startup contributes zero entries, losses or profit and retains the
prior session's counters. The actual fresh recovery showed no activity after the
expired launch and unchanged balance. This is account reconciliation, not broker
acceptance of the corrected short-target payload. That acceptance remains pending.

Expiry checks, local credentials/console consent, account baseline comparison,
market freshness, strategy signals, brackets, sizing and risk limits are unchanged.
Future expired launches still stop; this proof does not automatically restart them.
The renewed launcher must obtain fresh broker preflights and market warm-start
before a deterministic candidate can submit an order.

Verification: see the session handoff for final suite results. Tests cover retained
bytes and counters, refusal of preflight/final/receipt/order activity, balance and
readback failures, stale reports, tampering and interrupted reservation archival.
macOS is untested. No frontend source changed.

Files: MNQ-Pilot/pilot/practice_setup_resolution.py, practice_resolution.py,
practice_policy.py, practice_records.py (the latter three in the same directory);
MNQ-Pilot/tests/test_practice_setup_resolution.py; this report,
SESSION-HANDOFF.md, CURRENT_ARCHITECTURE.md and MIGRATION_ROADMAP.md.

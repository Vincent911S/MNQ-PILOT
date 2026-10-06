# Initial post-entry history visibility and interrupted-trade reconciliation

October 6, 2026 HST. Practice policy version v12.

## Observed failure

The broker acknowledged the corrected short bracket request. The immediately
following sequential REST read returned empty order/trade histories but a full
short position and two native exit orders from later endpoints. The saved
readback began before the server-reported parent creation timestamp. The runner
required the parent in the history collection immediately and halted with
Parent absent. Later recovery contains the filled parent, filled native stop,
cancelled target, matching fills/fees and flat exposure. This establishes a
non-atomic initial readback failure; it does not prove all provider timing cases.
The prior, separate post-fill ValueError remains unconfirmed.

## Bounded correction

An eight-second initial visibility deadline is anchored to entry dispatch, never
reset by another incomplete read. Grace requires an acknowledged parent that has
never been observed in history, no current historical orders/trades, and either
empty exposure or exactly one full-size, correct-direction position accompanied
by exactly two correctly tagged native stop/target orders with matching side,
quantity, geometry and working state. The limit-price constraint remains checked.
Different/missing protection, partial/unowned exposure, later disappearance of a
previously observed parent, or persistent absence retain the existing halt.

During grace the owner stays locked, entry/cancel/close permissions are absent,
no mutation is retried and only the next normal readback may resolve visibility.
Unknown open P&L is not shown as zero; UI reports reconciliation, not flatness.
Full parent, fill, position and protection validation must pass before management
resumes. The first observed position time anchors maximum hold, so waiting does
not reset that timer. All other sequential-read conflicts remain fail-closed.

Normal verified exits already return to scanning; regression coverage now walks
through the initial wait, protected position, two flat readbacks and subsequent
trade completion. It verifies counters remain cumulative. This is not permission
to ignore account limits or claim all broker timing races are solved.

## Closed trade and limits

A separate version-5 interrupted-management proof reuses strict two-round fill,
fee, balance, identity, freshness and terminal-order reconciliation. It preserves
all original artifacts and archives reservation bytes only after durable proof.
The actual short was resolved: gross -105, total costs 12.20, net -117.20. Cumulative
recorded account net is +455.60. The ledger includes the loss with management
interrupted attribution; it is not falsely labeled manual intervention or a fully
managed automatic strategy sample. No broker mutation was made during recovery.

The user explicitly chose to retain current limits until a full trade is managed
successfully. Three daily attempts are used, with one loss. No more entries in
that trading day. No reset, automatic re-arm, expanded duration, increased attempt
count, or overnight activation was performed. Existing 120-minute run, 3 attempts,
2 losses, 250 planned risk, 1000 daily net loss, native brackets, freshness and
session/account boundaries remain intact. Future trades must use normal fresh
preflights, source approval and local consent. Supervised provider validation is
required before treating the fix as reliable for unattended multi-trade runs.

## Verification

927 Windows Python tests passed, zero failed/errored/skipped; Practice subset 246.
47 JavaScript tests passed, zero failed/skipped. The exact retained faulty snapshot
also passes the new read-only grace predicate offline. macOS untested. Corrected
short payload acceptance/fill and native stop execution are now broker-evidenced;
continuous post-fix management remains live-unverified.

Files: MNQ-Pilot/pilot/practice_visibility.py, practice_candidate.py,
practice_policy.py, practice_trade_resolution.py, practice_resolution.py,
practice_records.py, practice_desk.py; MNQ-Pilot/tests/test_practice_visibility.py;
MNQ-Pilot/dist/practice-desk.js and tests/test_practice_desk.js; AGENTS.md;
this report, SESSION-HANDOFF.md, CURRENT_ARCHITECTURE.md and MIGRATION_ROADMAP.md.
Names after the first pilot path share that directory; document paths use docs/.

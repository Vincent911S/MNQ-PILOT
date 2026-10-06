# Cumulative Practice account dashboard

October 5, 2026 HST. User requests a cumulative account dashboard and broker
ledger rather than resetting the view at each process run.

The default Account overview now projects retained execution history for the
selected account across runs. Closed net, fees plus commissions, closed-trade
count, wins/losses, broker ledger, activity and candidate rankings accumulate.
Previews and independent forward-paper results do not enter account totals;
other account IDs remain isolated. Ledger identities prevent double counting.
A verified manual resolution replaces its stale original trade outcome and
appears with a manual-intervention label, while remaining excluded from automated
candidate performance. Original run/final/journal/resolution files are unchanged.

Live prices, positions, working orders, execution state, session P&L and risk
headroom retain the latest runner snapshot and its freshness rules. The ledger
and close counters describe recorded closes; current exposure stays in the live
position card. The P&L chart is explicitly cumulative closed-trade net, with open
P&L separate. It does not fabricate a continuous marked-equity history across gaps
or the manually managed interval. Unresolved runs are identified, not silently
converted into zero-P&L outcomes. History covers retained Practice experiment
records, not unrelated broker activity preceding the experiment baseline.

Run archives remain an explicit optional view; selecting one scopes its ledger
and review to that run. Default overview is cumulative. The current snapshot is
reused within the projection to avoid mixing successive live snapshots in one
response. No broker I/O, signal/risk/order logic or runtime schemas were changed.

Files changed:
- MNQ-Pilot/pilot/practice_desk.py
- MNQ-Pilot/dist/practice-desk.html
- MNQ-Pilot/dist/practice-desk.js
- MNQ-Pilot/tests/test_practice_desk.py
- MNQ-Pilot/tests/test_practice_desk.js
- docs/PRACTICE-CUMULATIVE-DASHBOARD.md
- docs/SESSION-HANDOFF.md
- docs/CURRENT_ARCHITECTURE.md
- docs/MIGRATION_ROADMAP.md

Verification: full Windows suite 905 passed, 0 failed/errored/skipped; focused
9-test dashboard rerun passed after the final snapshot-consistency adjustment.
JavaScript suite 45 passed, 0 failed/skipped. Browser inspection confirmed the
account overview, reconciled manual ledger row and cumulative totals. Only the
read-only dashboard server was restarted; active Practice execution continued.
macOS was not tested. Private runtime evidence remains excluded from Git.

Source hashes change with the dashboard Python module: the already-running
process remains on its loaded code; a later execution launch must use its normal
fresh preflight/local-approval process, never the prior source-hash manifest.
The original intermittent provider readback trigger remains unconfirmed. This
UI change is not its resolution or a new execution certification.

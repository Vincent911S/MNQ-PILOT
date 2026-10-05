# Practice connection investigation (v7)

October 5, 2026 HST. Feature branch `codex/practice-strategy-desk`, based on
`2ed5d92`. Scope: diagnose the stopped zero-trade execution without changing
strategy, risk, order behavior or market-freshness checks.

## Confirmed findings

The second candidate execution received 2,304 prints from 02:43:51 through
02:46:29 HST, then completed flat reconciliation at 02:46:31. It recorded 51
readbacks, zero candidate observations, zero mutation intents and zero trades.
Replay of preserved receipts produced only two completed minute bars; the
unchanged candidate requires at least 16. No entry evaluation was possible yet.

The feed retained its specific error only in memory; the runner saved the generic
CONNECTION_FAULT. Socket closure, malformed data and regressing timestamps cannot
be distinguished retrospectively. We have not proven which occurred. The old UI
incorrectly treated any reconciled flat stop as a successfully completed run.

## Changes

- Persist one feed-fault event, with fixed error text or exception class, stage,
  timestamp, last frame/ping time, frame count and bounded existing observations.
  Server-close diagnostics contain boolean flags only, never provider error prose.
- Keep fault details in status and immutable FINAL and expose them to the desk.
- Display early termination truthfully, including older archives. Show history
  progress separately from full execution readiness. Counting 16 bars alone does
  not bypass existing coverage, freshness, signal, account or risk gates.
- Add a 60–1,200 second preview duration option and a dedicated 20-minute launcher.
  Execution cannot use this option to override its existing duration limit.
- Version the reviewed source as v7; disarm the local manifest after a separate
  byte-verified backup. Original records and runtime databases are untouched.

No reconnect, resubscription, broker retry or transport validation relaxation is
implemented. This is an observability/display fix, not a verified connection cure.

## Controlled provider check

Close competing Topstep browser/API sessions. Run `MNQ-Pilot/Check-Practice-Connection.cmd`
on Windows (or invoke the `.command` counterpart with bash on macOS, untested).
Enter credentials locally and leave the console open until the preview stops.
The pinned Practice account receives read-only calls and market subscriptions;
the preview cannot place, cancel, modify or close orders. All evidence stays in
ignored `MNQ-Pilot/reports/practice-runs/`; preserve every run and backup.

Pass requires a full 1,200-second observation ending at DURATION_LIMIT, no feed
fault, no coverage resets, fresh validated quotes/trades, at least 16 completed
minute bars, successful final flat reconciliation, unchanged balance and zero
mutation intents. A run with no candidate signal can pass connection validation;
it does not certify fills or candidate profitability. Any early fault, freshness
or coverage failure, unresolved readback or unexpected exposure fails the check.
Inspect the saved subtype/stage before selecting a fix; do not force an order to
make this diagnostic pass. Repeated connection stability is still not a guarantee.

Only after reviewing this evidence should the existing approved bounded Practice
envelope be locally re-armed with current hashes, baseline, expiry and explicit
console confirmation. No order launcher was started by this implementation.

## Verification and exact files

Windows: 843 Python tests passed, 0 failed, 0 errored, 0 skipped. Targeted Practice
subset: 162 passed. JavaScript: 40 passed, 0 failed/skipped. Browser verification
of the unchanged failed archive shows “Stopped early — connection fault”, locked
orders and historical “Flat at final readback”. macOS/provider capture pending.

Application files under `MNQ-Pilot/`:

- `pilot/practice_smoke_feed.py`
- `pilot/practice_candidate.py`
- `pilot/practice_desk.py`
- `pilot/practice_policy.py`
- `dist/practice-desk.js`
- `tests/test_practice_feed_diagnostics.py`
- `tests/test_practice_desk.js`
- `Check-Practice-Connection.cmd`
- `Check-Practice-Connection.command`

Documentation: this report, `SESSION-HANDOFF.md`, `CURRENT_ARCHITECTURE.md` and
`MIGRATION_ROADMAP.md`. No runtime evidence, credentials or screenshots are committed.

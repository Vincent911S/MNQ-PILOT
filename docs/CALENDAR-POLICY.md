# Calendar policy evidence

Follow-up: [M1 closeout](M1-CLOSEOUT.md) adds one source-bound real override for
analytical 2026-09-07 (MNQ Labor Day, previous 18:00 through 13:00 New York).
Its source was verified in CME's interactive product calendar. Other unknown
dates and contract-expiry exclusions remain. The no-overrides description
below is the historical state of the original policy increment.

The coverage calendar is diagnostic acquisition metadata. It does not change
strategy hours, paper-account rules, risk limits, order behavior, or the existing
18:00 New York analytical `trading_day` convention.

The shipped calendar now loads only in evidence-required schema version 1. Each
source record carries a stable ID, an official CME HTTPS URL, its review date,
and a limited claim scope. Evidence records bind those IDs to the exact regular
intervals, holiday-affected ranges, or expiry rule stored in the policy and to an
explicit date range. Override evidence must bind the exact override intervals;
an empty list is an explicit closure. Changing evidence metadata changes the
calendar hash embedded in readiness reports, history plans, and replay bundles.

This metadata records review of the cited public pages. It is provenance,
not a cryptographic proof or a promise that a remote page will never change. The
regular-hours and quarterly third-Friday facts were reviewed from the
[CME Micro E-mini FAQ](https://www.cmegroup.com/articles/faqs/micro-e-mini-equity-index-futures-frequently-asked-questions.html)
on 2026-09-18 UTC. The conservative 2026 holiday-affected ranges were reviewed
from [CME's trading-hours calendar](https://www.cmegroup.com/trading-hours.html)
on the same date. That calendar warns that holiday schedules are subject to
change and commonly finalized close to the holiday.

No exact MNQ holiday closure or shortened-session times were verified, so the
shipped policy contains no overrides. Holiday-affected dates remain unavailable
rather than being treated as ordinary hours or verified closures. Quarterly
third Fridays also remain unavailable, and a generic holiday override cannot
clear that contract-expiry uncertainty. This is conservative diagnostic
overblocking, not a claim that the exchange is closed on expiry Friday. CME also
notes that Friday US-holiday trading can carry the next valid clearing trade date;
the policy retains the application's 18:00 New York analytical date rather than
claiming a Globex clearing-date mapping. See the
[CME advisory](https://www.cmegroup.com/notices/electronic-trading/2026/02/20260223.html).
Dates outside 2026 remain unavailable.

Malformed policies, unknown claims, missing or mismatched evidence, invalid
timezones, and oversized files make the default calendar unavailable. Legacy
synthetic and recorded policies without the opt-in marker remain readable for
test and replay compatibility. Evidence-required intervals must stay within the
prior-day 18:00 through analytical-day 18:00 New York boundary.

## Verification and changed files

Local Windows Python 3.12.10 verification completed with **307 passed, 0 failed,
0 errored, 0 skipped** in 10.433 seconds. The sole early failure was a
metadata-hash assertion; the final run was clean and showed no trading
regression. Implementation commit `953574ed278b033b5f4d00c6da261d4f5539dd34`
matches the clean remote branch.

CI run [35295583902](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35295583902)
passed all four Windows/macOS jobs, each with **307 passed, 0 failed, 0 errored,
0 skipped**: macOS 3.12.10 (`105447338998`), macOS 3.11.9 (`105447339213`),
Windows 3.11.9 (`105447339220`) and Windows 3.12.10 (`105447339221`). The
docs-only follow-up did not alter the tested code.

No authenticated provider tests or broker/runtime actions were performed;
existing runtime databases and recordings remain untouched. The repository audit scanned 166 objects and
found 0 secret candidates, 0 forbidden paths and 0 tracked ignored files.

The original golden output is unchanged. Its original policy input remains pinned
to baseline `7141a5d1b8f8f52bc91acc2f1b43695d48299780`; replay with the current
policy differs only in the expected calendar version/hash metadata.

The current increment covers exactly these files:

- `MNQ-Pilot/calendar-coverage.json`
- `MNQ-Pilot/pilot/coverage_calendar.py`
- `MNQ-Pilot/tests/test_calendar_policy.py`
- `MNQ-Pilot/tests/test_acceptance_matrix.py`
- `MNQ-Pilot/tests/test_readiness.py` (mock interface)
- `MNQ-Pilot/tests/test_replay_bundle.py`
- `MNQ-Pilot/tests/fixtures/replay-golden-calendar.json`
- `docs/CALENDAR-POLICY.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

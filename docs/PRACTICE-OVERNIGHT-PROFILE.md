# Bounded overnight Practice profile

Latest state: the initial execution launch blocked before completed preflight
with ProjectXError and no order attempt. Fresh read-only recovery passed; the
failed startup is reconciled with all prior counters preserved. Its original
cause remains unknown. Old approval is archived; the updated-code preview passed
at 02:25 HST and reviewed startup approval expires at 02:55:56 HST. Execution
was verified running/observing at 02:28 HST after local confirmation, with all
three candidates ready and no feed fault. Full-trade management is still pending. See
[provider startup recovery](PRACTICE-PROVIDER-STARTUP-RECOVERY.md). The earlier
launcher/approval description below records the initial handoff, not current
execution permission.

October 6, 2026 HST. User explicitly approves six total attempts per trading day
and up to six hours for an experimental Practice run. Earlier standard limits
and the supervised-first restriction are superseded only within this profile.
This is not a claim of reliable/certified unattended provider management.

## Scope

V13 adds test_profile=overnight-v1 alongside the default standard profile.
Overnight is allowed only with the three-candidate team, max_entries=6 and
duration_minutes=360. These exact bounds are validated; arbitrary manifest
increases are refused. Legacy policies without the field default to standard,
retaining max_entries=3 and duration_minutes=120. Existing evidence stays valid.

Unchanged: frozen candidates, signals, ATR/target geometry, fixed priority,
one account owner, 5–10 contracts, $250 planned risk, $1,000 daily net loss,
two-loss stop, $1,500 objective, overall drawdown/$200 reserve, native brackets,
10-minute maximum hold and 15-second entry expiry. Freshness, session/calendar,
rollover, broker-state validation and uncertainty stops remain. No mutation retry,
automatic resume, counter reset or strategy promotion.

The daily maximum is total attempts, not six new attempts after each restart.
Previously reconciled fills/rejections carry through the shared account path.
The last verified three attempts and one loss leave three more attempts and one
more loss before the respective stop. The six hours is a maximum; a risk,
profit, session, data or reconciliation stop may end the run earlier.

## Local workflow

Prepare with python -B -m pilot.practice_candidate --prepare --team --overnight.
This creates a separate disarmed candidate-overnight-manifest.json without
replacing an existing manifest. Check-Practice-Overnight.cmd runs the read-only
preview; Test-Practice-Overnight.cmd selects --team --overnight --execute.
The launcher and stored profile must match before credentials are requested.

Review a fresh preview, preserve the prior manifest, pin the exact source hashes
and broker baseline, then give bounded startup approval. The console displays
used attempts/losses, 360 minutes, all limits and the experimental status. The
user must enter the distinct APPROVE OVERNIGHT TEAM ... SIX ATTEMPTS SIX HOURS
phrase locally. Execution still performs fresh broker preflights and historical
warm-start. A new profile never enables orders by itself.

The fresh overnight preview passed: 90 minutes seeded, 20 account readbacks,
flat exposure and unchanged account path. The initial disarmed manifest was
archived before bounded source/baseline approval. Execution launcher is open
for user credentials and local confirmation; execution is not yet confirmed.
No broker orders were submitted during implementation. All actual reports,
credentials, account identifiers and approval artifacts remain excluded from Git.
Post-fix continuous trade management remains unverified with the provider.
If uncertainty returns, execution halts and native protection remains; no
unconditional promise to keep trading through the night is made.

## Verification

Windows full suite: 933 passed, zero failed/errored/skipped. Practice subset: 252
passed. Frontend unchanged; last JavaScript suite remains 47 passed.
New tests cover standard/legacy compatibility, exact profile bounds, daily count
and loss carry, unchanged geometry, separate disarmed preparation, refusal to
overwrite manifests and wrong-launcher refusal before credentials. macOS untested.

Files: MNQ-Pilot/pilot/practice_policy.py and practice_candidate.py;
MNQ-Pilot/tests/test_practice_overnight.py; MNQ-Pilot/Check-Practice-Overnight.cmd;
MNQ-Pilot/Test-Practice-Overnight.cmd; AGENTS.md; docs/SESSION-HANDOFF.md,
CURRENT_ARCHITECTURE.md, MIGRATION_ROADMAP.md and this report.

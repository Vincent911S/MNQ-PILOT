# First real runtime provenance migration — verified offline

Verified at **2026-09-16 20:37:44 UTC / 10:37:44 HST** with explicit user
authorization. No ProjectX/Topstep credentials or network connection were used.
The selected session preference was `all`, so the unambiguous target was:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\data\shadow-independent.sqlite`

The retained, verified pre-migration backup is:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\data\backups\shadow-independent-before-provenance-69971429eae14a0891ecac5021cb41be.sqlite`

The original database remains at its original path, with its historical rows
intact. The backup remains separate and unchanged. `shadow.sqlite` was not
migrated; selecting a non-all-hours mode later can still trigger its own backup
and migration on Connect.

## Checks and result

Preflight found no active Python app process, no recovered open paper position,
no existing provenance table and no migration backup. SQLite integrity passed.
The exact existing `prepare_recording` function was used, not an alternative
migration. A SQLite authorizer denied creation of `print_provenance` unless a
new backup had already passed full integrity and matched every original table's
ordered-row SHA-256. Only after that verification was CREATE allowed.

| Table | Before | After |
| --- | ---: | ---: |
| `prints` | 735,026 | 735,026 |
| `trades` | 27 | 27 |
| `state` | 2 | 2 |
| `events` | 138 | 138 |
| `decisions` | 80 | 80 |
| `print_provenance` | Absent | 0 |

All five original table hashes match before/after and match the retained backup.
Their schema definitions are unchanged. Full `integrity_check` returned `ok`;
`foreign_key_check` returned no errors. `PRAGMA user_version` remains 0: this
migration uses an additive provenance table with a per-receipt schema-version
field, not a global SQLite user-version bump. New enriched receipts use schema 1.

**Dropped: 0. Rewritten: 0. Quarantined: 0.** All 735,026 legacy prints remain
explicitly unknown through the provenance left join. No historical identities
were fabricated, and no synthetic receipt was inserted into the real database.
Enriched field population and atomic insertion are verified on disposable
databases; their real-world population awaits new accepted live receipts.

The complete offline suite immediately after migration passed **201 tests,
0 failures, 0 errors, 0 skips** (7.468 seconds), including backup restore and
mixed/incomplete replay-identity rejection. The actual recorded data was not
used for strategy evaluation or optimization. Subsequent read-only verification
again confirmed the source and backup still match all original table hashes.

The ignored local detailed report is
`.local-backups/runtime-migration-verification.json`; migration verification
scripts and test logs also remain ignored. Neither database nor backup is in Git.

## First Connect and recovery precautions

The all-hours journal is now prepared; the next Connect should reuse its table
without creating another migration backup. Keep this pre-migration backup.
Other unmigrated journals still require their own successful backup before
schema changes. Use one writer per database and sufficient disk space; avoid
concurrent Windows/macOS or cloud-sync access to active SQLite/WAL files.

Do not overwrite a running database, delete the backup, or combine an old backup
with a newer WAL. For recovery, stop writers, preserve the current database and
WAL/SHM as a separate recovery set, and test a backup copy in a clean directory.
This backup excludes any receipts/account changes after its snapshot. Git
rollback alone cannot restore runtime state.

# MNQ PILOT pre-migration baseline

The existing local `MNQ-Pilot/` application is the authoritative source for this
baseline. No application code, trading rules, launchers, configuration values,
or dashboard assets were changed during repository initialization.

## Repository layout and inspection

- `MNQ-Pilot/pilot/`: Python application, market calculations, paper engine,
  strategies, historical startup, backtests, adaptive research, diagnostics,
  SQLite journals, ProjectX transport and separate Practice execution runner.
- `MNQ-Pilot/dist/`: required HTML, JavaScript and CSS dashboard assets.
  These are tracked; there is no separate frontend build source in this package.
- `MNQ-Pilot/tests/`: 11 existing unittest modules.
- Windows and macOS setup/launch scripts and pinned Python requirements are
  preserved. The existing Windows environment uses Python 3.12.10.
- `config.json` and `paper-settings.json`: reviewed and retained with the
  current settings. They contain strategy/risk settings and paper preferences,
  not credentials. Do not add credentials to these tracked files.
- Existing documentation is preserved. `README.md` still describes 0.4 while
  `README-UPDATE.md` describes 0.7; this discrepancy is left for later work.
- The complete directory inventory includes an installed virtual environment,
  Python caches, 45 SQLite databases with WAL/SHM companions, downloaded history,
  adaptive state, and a generated first-backtest diagnostics report.

All 55 non-environment/non-cache/non-data files were read by the audit scanner;
Python files were syntax parsed. Credential handling, persistence locations,
launchers, test isolation, and configuration were inspected. Pattern scans for
private keys, common tokens, JWTs and literal credential assignments found no
matches. This is a repository intake audit, not a full trading-logic or security
certification.

## Exclusions and recovery boundaries

`.gitignore` excludes environment files, credential/key files, virtual
environments, caches, logs, local data, database sidecars, generated reports,
archives and local backups. The original excluded files remain on disk.
The generated `docs/first-backtest/` output is excluded; its narrative review
remains tracked.

Git recovers application source and the reviewed configuration snapshot.
It does **not** back up excluded market history, runtime research state,
credentials or databases. Preserve those separately before future migration
steps that touch them. Shut down the app cleanly before a filesystem database
backup, and preserve any remaining WAL/SHM companions with their database.
Never use `git clean -fdx` here: it would remove ignored local data.

## Baseline validation

The existing suite was invoked from `MNQ-Pilot/`:

```powershell
& ./.venv/Scripts/python.exe -B -m unittest discover -s tests -q
```

The initial sandbox run encountered temporary-directory access restrictions.
A rerun outside that sandbox completed 150 tests with **21 errors** and no
reported assertion failures. The returned tracebacks show Windows file-lock
errors during cleanup of temporary SQLite databases. These pre-existing test
cleanup issues were not repaired for this baseline. Test doubles exercise
Practice order handling; no trading launcher or authenticated broker session
was started by this audit. macOS execution was not tested.

## Local Git references

- `main`: initial application baseline.
- Annotated tag `pre-migration-v0.7`: immutable-by-convention recovery reference.
- `dev/multi-agent-migration`: branch for future migration work, initially at
  the same baseline commit.

No remote is configured and nothing is pushed. Publishing requires explicit
user authorization. Keep the baseline tag unchanged.

To inspect the baseline without disturbing the working app or its runtime data,
export the tracked files to a separate location from the repository root:

```powershell
git archive --format=zip --output=../MNQ-Pilot-pre-migration-source.zip pre-migration-v0.7
```

The archive contains source and reviewed settings only; it excludes runtime
data and the Python environment. Recreate the environment using the supplied
setup script when restoring to a new location. Inspect a baseline with
`git show pre-migration-v0.7` and continue development on the migration branch.

# Test stabilization after the pre-migration baseline

Baseline: `c2f2db9`, tagged `pre-migration-v0.7`. No architecture migration was
performed. Validation used the existing Windows Python 3.12.10 environment.

## Results

| Run | Total | Passed | Failed | Errored | Skipped |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reproduced baseline | 150 | 129 | 0 | 21 | 0 |
| After stabilization | 158 | 158 | 0 | 0 | 0 |

Run from `MNQ-Pilot/`:

```powershell
& ./.venv/Scripts/python.exe -B -m unittest discover -s tests -v
```

The final full run completed in 6.928 seconds. Full before/after logs are kept
locally in the ignored repository-root `.local-backups/` directory as
`test-stabilization-before.log` and `test-stabilization-after.log`.
Tests ran with normal Windows temporary-directory access outside the sandbox.
The earlier audit's sandbox access-denied errors are distinct from the
reproduced `WinError 32` database file locks.

## Root causes of the 21 errors

All 21 are `PermissionError: [WinError 32]` while deleting a temporary SQLite
database. No test reported an assertion failure. Multiple tracebacks within
one error describe the original unlink and the cleanup retry, not separate
test errors.

| Test group | Errors | Resource ownership problem |
| --- | ---: | --- |
| `test_server.ServerTests` | 7 | HTTP server closed, but the App's current demo journal remained open. |
| `test_history_startup.StartupTests` | 6 | Feed stop did not close the current shadow journal; replacing the initial demo journal also left its connection unclosed. |
| `test_scalps.DataRecoveryTests` | 5 | App journals were not closed before deleting the fixture directory; source/session replacements left old connections, and the preferences test created a second unclosed App. |
| `test_sessions.SessionTests` | 2 | TemporaryDirectory exited with an App still owning its current connection; source/session replacements also lacked explicit release. |
| `test_backtest.JobTests.test_active_feed_blocks_backtest_mutations` | 1 | A local App created to test the guard was not closed before fixture deletion. |

These categories overlap at the underlying cause: missing explicit database
connection ownership and fixture cleanup order. Windows correctly rejects
unlinking open SQLite files. Garbage collection may release an abandoned
connection eventually, so which database appears first in an error can vary.
Suppressing cleanup errors, adding sleeps, or forcing garbage collection would
hide the ownership bug and was not used.

`Journal` opens SQLite in WAL mode. Its `with self.db` blocks commit or roll
back transactions; they do not close the connection. `App.stop()` is a feed
operation, and the dashboard still needs the journal afterward. Its semantics
remain unchanged.

## Fixes and additional lifecycle findings

- Added an explicit, lock-protected, repeatable `Journal.close()`.
- App source/session/demo replacements now close the previous journal after
  successfully constructing its replacement. A failed Engine construction
  closes the new journal and retains the current one.
- Added `App.close()` for a quiescent App. It refuses to close while a feed,
  history, or backtest worker is alive. Callers must stop serving HTTP and stop
  any watchdog before using it. It does not flatten, cancel orders, save a new
  trading state, or change feed-stop behavior; production process shutdown was
  not redesigned in this task.
- Fixtures release resources in reverse acquisition order using unittest
  cleanups or `contextlib.closing`. HTTP fixtures stop and join their server
  before closing journals, then remove their temporary directory.
- A separate recorder-export leak was found during inspection, outside the
  original 21 errors: `with sqlite3.connect(...)` managed a transaction rather
  than connection lifetime. `contextlib.closing` now closes that read-only
  connection on both successful export and exceptions.
- Adaptive workers already close their journals in their worker's `finally`
  block, and the backtest runner already closes its in-memory journal in
  `finally`. Those paths were left unchanged. CLI process-lifetime connections
  and existing in-memory test helpers are outside these temporary-file errors;
  this change does not claim a complete application shutdown redesign.

Eight new tests check explicit connection closure, preserved committed state,
source/session/demo replacement, replacement-construction failure, unchanged
trading state during resource release, active-worker guards, and recorder
export success/error cleanup. They retain connection references and assert
that querying a closed connection fails, so POSIX unlink behavior cannot mask
the regression. No new dependencies or Windows-only cleanup tricks are used.
macOS execution has not been performed.

The application has genuine **non-strategy resource-lifecycle defects**, plus
test teardown defects. These errors provide no evidence of a signal, strategy,
risk-rule, order-routing, or execution defect. Passing these tests is not a
claim about profitability or untested broker integration.

## Exact changed files

- `pilot/journal.py`
- `pilot/server.py`
- `pilot/backtest_jobs.py`
- `tests/test_backtest.py`
- `tests/test_history_startup.py`
- `tests/test_scalps.py`
- `tests/test_server.py`
- `tests/test_sessions.py`
- `tests/test_resources.py` (new)
- `docs/TEST-STABILIZATION.md` (this report)

All paths above are relative to `MNQ-Pilot/`. Strategy modules, parameters,
risk rules, order logic, configuration, dashboard assets, and runtime data
were not edited. The original baseline commit and tag remain intact.

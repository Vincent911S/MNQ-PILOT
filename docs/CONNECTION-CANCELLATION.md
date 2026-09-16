# Connection cancellation reliability change

Implemented on 2026-09-16 following approval of the first bounded reliability
step in `MIGRATION_ROADMAP.md`. This resolves the reproduced connection lifecycle
race F1 from the architecture audit; it does not implement M1 or other audit fixes.

## Root cause and change

`App.connect` previously performed contract discovery without checking whether
Stop had occurred while discovery was blocked. It then started history and a
stream. Stream callbacks were bound directly to the app, allowing late status,
fault, disconnect or print callbacks to mutate stopped/replaced state.

The connection now captures its cancellation event as a generation identifier.
Under the app lock it checks that identifier and cancellation before publishing
the client, starting history and publishing the stream. Callback delivery uses
the same checks and lock. Stop serializes cancellation with publication; the
worker closes its stream on exit. Cancelled lookup failures cannot halt a
replacement engine or overwrite the stopped status.

Historical progress now checks cancellation. Source replacement waits until an
existing history worker exits, preserving its ownership and cleanup tracking.
Existing history success/failure handoff guards remain intact. No worker join
was added under the app lock.

`TradeStream.run` checks cancellation after login and after socket creation.
If socket creation returns after Stop, the existing finally block closes the
socket without sending a handshake. This is market-data transport only; no
broker order method, strategy, parameter, sizing or execution rule changed.

## Validation

Ten deterministic tests use fake clients/transports, thread events and temporary
databases. They cover stopped contract discovery, late errors and callbacks,
active callback/error forwarding, repeated running-stream stop/start, successful
and failed cancelled history work, source replacement while history drains,
stopped login and stopped socket creation. Worker joins have three-second test
deadlines. App fixtures explicitly verify the journal connection is closed, which
also detects leaks on platforms that permit unlinking open files.

The initial eight regression tests against the original code produced six
failures and one error (the obsolete print callback reached the replacement
engine); one active-path control passed. All eight passed after the fix. Two
additional cleanup/repetition tests were added. An overly broad new assertion
that the data directory contained no subdirectories was corrected to compare
against the pre-existing directory set; it now detects leaked temporary folders
without rejecting the normal BacktestJobs directories.

Final full Windows suite: **168 passed, 0 failed, 0 errored, 0 skipped**, in
6.951 seconds. `git diff --check` also passes. Logs remain ignored under
`.local-backups/`. No authenticated network or broker validation was performed.
The tests use portable Python APIs, but macOS execution has not been verified.

## Scope and operational limits

Cancellation is cooperative. It does not forcibly interrupt an in-flight
blocking REST request or socket creation. Workers drain after those calls return
or time out; the transport retains its existing timeouts/retry behavior. The
three-second test deadlines apply to controlled fake transports, not a promise
of three-second shutdown against the provider. Reconnect/source replacement may
briefly return a wait-for-history-worker message until that worker exits.

This is not a complete server/watchdog shutdown redesign, historical reconnect
backfill, release-identity change, or broker execution refactor. Those remain
separate proposed scopes. No automatic merge or push is part of this change.

Changed implementation/test files:

- `MNQ-Pilot/pilot/server.py`
- `MNQ-Pilot/pilot/projectx.py`
- `MNQ-Pilot/tests/test_connection_lifecycle.py`
- `docs/CONNECTION-CANCELLATION.md` (this record)

The preceding architecture documentation was checkpointed separately as
`07290ef`; the fix is on `fix/connection-cancellation`. The original `main` and
`pre-migration-v0.7` references are unchanged.

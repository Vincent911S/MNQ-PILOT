# M1 acceptance hardening and offline CI

Current gate status and real-recording evidence are consolidated in
[M1-CLOSEOUT.md](M1-CLOSEOUT.md). Counts and remaining-scope recommendations
below describe the original acceptance/CI increment, not the latest checkout.

Approved increment from `be97af4c05be5e9cb68954af9aec6b968e93eeea`, implemented
on `codex/m1-acceptance-ci`. This adds acceptance evidence and CI infrastructure;
no file under `MNQ-Pilot/pilot/`, risk configuration or strategy formula changes.
M1 is not yet a claim of complete provider delivery or production certification.

## Acceptance matrix

The new synthetic live-App capture/offline replay tests assert parity and explicit
expected behavior for:

- Session-open UTC anchors before/after spring and fall US DST changes.
- London 08:00 local anchors during US/UK DST mismatch weeks in March/October.
- Futures-day rollover with fresh current-session volume and anchor.
- Friday-to-Sunday reopening without claiming missing previous-day coverage.
- Missing interior minutes staying invalid rather than becoming ready.
- Unverified holiday coverage staying unavailable with a date-qualified reason.
- An embedded synthetic shortened-session policy flagging observations after its
  close while leaving existing paper risk/session hours unchanged.
- Fresh adaptive champions, stale selections returning to baseline and unknown
  champions remaining at baseline. Recorded effective controls replay identically.
- Selection changes being deferred while a real synthetic pending entry or paper
  position exists; captured decisions and trade outcomes still match replay.

Synthetic calendar overrides are test inputs, not new exchange holiday claims.
The pre-existing golden fixture remains unchanged. These tests do not rerun or
certify the asynchronous research worker's entire candidate-selection history.

Local Windows Python 3.12.10: **280 passed, 0 failed, 0 errored, 0 skipped**
in 10.215 s, using the offline CI entry point. The first run had one assertion
failure because the expected holiday reason omitted its existing date suffix;
the assertion now checks the precise reason. No application behavior was changed.

## CI design

`.github/workflows/offline-tests.yml` runs a four-job matrix: Windows and macOS,
each with Python 3.11 and 3.12. It installs only the existing pinned requirements.
`PYTHONTZPATH` is empty so both hosts use the pinned `tzdata` package. That makes
CI time-zone evidence reproducible; it does not test every OS-supplied time-zone
database a developer might have installed.

The workflow follows GitHub's documented [Python matrix setup](https://docs.github.com/en/actions/tutorials/build-and-test-code/python)
and [read-only checkout permissions](https://github.com/actions/checkout).
Checkout and setup-python are pinned to verified commit hashes. Git permissions
are `contents: read`; checkout does not persist credentials. No broker secrets,
deployment, account access, recorded market data or runtime databases are supplied.
There is no artifact upload or dependency-cache upload. The dependency-install
step uses the network; the test step is offline except for loopback HTTP tests.

The runner clears broker-related environment variables and installs a Python
audit hook rejecting external socket connections, datagrams and getaddrinfo DNS.
This is a test-process guard, not an OS firewall or a sandbox for hostile code.
It preserves local HTTP tests and reports exact test totals and platform/version.
Three runner tests check connection rejection, loopback allowance and environment
cleanup. All SQLite/data fixtures remain temporary and resource cleanup errors
remain failures.

Run locally from `MNQ-Pilot/` with the appropriate environment:

```text
python -B tools/run_offline_tests.py
```

Workflow triggers cover application, workflow and attributes changes on pushes
and pull requests, plus manual dispatch where GitHub permits it. Documentation-
only handoff commits do not rerun unchanged code. Existing `main` and development
branches are not merged or rewritten. `.gitattributes` keeps shell launchers and
workflow YAML LF; executable bits and Python source line endings are unchanged.

## Remote verification

Verified **2026-09-17 01:46 HST / 11:46 UTC** against implementation commit
`31397ceea1f67acb85c70a221f453f6979744f7a`.
[GitHub run 35175658046](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35175658046)
completed successfully. Exact totals below were read from each job's test log,
not inferred from the workflow file or a green aggregate status.

| Hosted platform | Python | Passed | Failed | Errored | Skipped |
| --- | --- | --- | --- | --- | --- |
| Windows | 3.11.9 | 280 | 0 | 0 | 0 |
| Windows | 3.12.10 | 280 | 0 | 0 | 0 |
| macOS (Darwin) | 3.11.9 | 280 | 0 | 0 | 0 |
| macOS (Darwin) | 3.12.10 | 280 | 0 | 0 | 0 |

The offline suite is now tested on both platforms. This does not certify macOS
desktop launcher behavior, authenticated provider connectivity, real reconnects
or broker execution. The pinned time-zone policy and synthetic inputs apply.
The verification follow-up changes documentation only; application, tests and
workflow remain exactly those exercised at the implementation commit.

The initial attempt to inspect remote CI was interrupted by an automatic-review
usage-limit rejection after the push had succeeded. On the user's explicit
resume, read-only status and log retrieval succeeded; no CI workaround or rerun
was needed. No application changes were required to make the matrix pass.

## Remaining scope and next recommendation

Provider acknowledgement/sequence semantics, controlled real reconnect evidence,
complete product-specific holiday coverage and required-lookback budgets remain
open. The conservative unverified calendar dates and existing 14-day retrieval
limit have not changed. No live activation, L2/order-flow or agent implementation
is included.

Next recommended bounded M1 increment: **coverage-driven historical retrieval
within explicit request/storage limits**, preserving calculation and risk rules
and refusing to treat unverified calendar coverage as complete. Review CI results
and remaining M1 gates before authorizing or starting it.

## Exact files changed

- `.gitattributes` (new)
- `.github/workflows/offline-tests.yml` (new)
- `MNQ-Pilot/tools/run_offline_tests.py` (new)
- `MNQ-Pilot/tests/test_offline_runner.py` (new)
- `MNQ-Pilot/tests/test_acceptance_matrix.py` (new)
- `docs/M1-ACCEPTANCE.md` (new)
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

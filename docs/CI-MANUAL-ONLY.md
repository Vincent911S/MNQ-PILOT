# Offline acceptance: manual-only pause

October 6, 2026: the user requested manual-only GitHub Actions while their included
minutes are exhausted. `.github/workflows/offline-tests.yml` now has only
`workflow_dispatch`; its Windows/macOS and Python 3.11/3.12 matrix is unchanged.
No paid usage, budget change or manual cloud run was requested or started.

Local tests and private feature-branch pushes continue. A local test pass is not
a new macOS or cloud pass. The reported recent Actions failures have not been
independently diagnosed from their remote job logs.

This change applies to the workflow version on `codex/practice-strategy-desk`.
Other branches retaining push/PR triggers may still run their own workflow
versions. No default-branch merge or repository-wide Actions disablement was made.
Manual dispatch availability also depends on the workflow being present on the
repository's default branch and available Actions capacity. Re-enable automatic
triggers only when requested.

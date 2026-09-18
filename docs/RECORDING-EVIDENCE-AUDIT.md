# Offline recording evidence audit

This bounded M1 increment adds a read-only structural auditor for an explicitly
selected SQLite journal. It enables a later controlled provider-evidence review;
it does not collect provider data, authenticate to any service, verify provider
delivery completeness, or certify replay/session/decision parity.

Run it from `MNQ-Pilot/` with an explicit source:

```text
python -m pilot.cli audit-recording --database PATH [--output NEW_JSON_PATH] [--max-rows N]
```

The command has no default database. It opens SQLite with `mode=ro`, starts one
consistent read transaction, streams rows, and closes the connection explicitly.
It never constructs `Journal`, calls `prepare_recording`, migrates schema, or
creates the normal `data/` directory. JSON output is optional and uses exclusive
creation, so it cannot replace its source or another existing file. For stable
evidence while a writer may be active, stop the writer or audit a consistent
SQLite backup. Read-only SQLite can still coordinate with an existing WAL through
shared-memory files; the auditor deliberately does not use `immutable`, which can
ignore committed WAL content.

## Report meaning

Every report states `evidence_scope: persisted_prints`,
`provider_delivery_completeness: unverified`,
`receipt_sequence_basis: local_receipt_order`, and `controls_trading: false`.
Journal insertion happens before some bootstrap and engine-input checks, so a
persisted print is not necessarily an engine-applied input. The report does not
claim decision parity, readiness, complete raw provider delivery, or session
coverage.

The auditor reuses the production `Print` and `TradeEvent` validators, with strict
SQLite integer checks for persisted IDs, volume, and side. It reports only stable
reason codes, counts, and a global bounded set of row-ID examples. It never echoes
raw invalid values, event payloads, credentials, account state, or trade records.
Complete valid provenance is grouped by exact contract and connection identity;
legacy/unknown identities are not merged into those groups.

Status has deliberately narrow semantics:

- `observed`: a complete bounded scan found structurally valid persisted evidence.
- `invalid`: a complete scan confirmed malformed prints/provenance or chronology/
  identity violations.
- `unavailable`: the journal is empty, contains legacy unknown rows, or has no
  complete valid identity.
- `incomplete`: a row or group limit stopped the scan.

`observed` does not mean ready, provider-complete, exchange-complete, or suitable
for strategy evaluation. A negative receive/event skew is a clock observation,
not by itself structural invalidity. A local receipt forward hole can result from
a receipt rejected before journal insertion and is not evidence of provider packet
loss. A first sequence above one marks an unobserved prefix, also not proven loss.

## Bounds and checks

Defaults are 2,000,000 rows, 1,000 exact identity groups, and 100 row-ID examples
across the entire report. The scan keeps running counters per group and does not
accumulate sequence sets or rows. Counts label whether they describe the whole
read snapshot or only scanned rows, and a limit makes `scan_complete` false.
The schema checks, total SQL count, and dangling-provenance SQL count cover the
whole snapshot and are not capped by `max_rows`; the bound limits streamed row
processing and memory, not total database query time. An `incomplete` report can
still contain confirmed anomalies from the scanned prefix.

Checks cover invalid prints, absent/partial/invalid provenance, dangling provenance
rows, sequence duplicate/regression, timestamp regression, obsolete connection
epoch reappearance, and one connection reused across contracts. Diagnostic
observations cover local receipt forward holes and receive-before-event skew.
Groups include event/receive time bounds and skew extrema; percentiles are not
claimed.

Only synthetic temporary SQLite fixtures are used in tests. No runtime database,
recording, provider connection, broker credential, order path, strategy formula,
risk limit, or execution behavior is touched.

## Verification

Local Windows Python 3.12.10 verification passed **321 tests, 0 failed, 0
errored, 0 skipped** in 11.536 seconds through the offline network guard. The 14
focused auditor tests are included in that total. Implementation commit
`2deed997c503c7b9e6a5b17d051963b6d1a8437a` passed all four jobs in
[CI run 35390225734](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35390225734),
each with **321 passed, 0 failed, 0 errored, 0 skipped**: macOS Python 3.11.9
(`105746599440`), macOS Python 3.12.10 (`105746599645`), Windows Python 3.11.9
(`105746599654`), and Windows Python 3.12.10 (`105746599743`).

The increment changes exactly these seven files:

- `MNQ-Pilot/pilot/cli.py`
- `MNQ-Pilot/pilot/recording_audit.py`
- `MNQ-Pilot/tests/test_recording_audit.py`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/RECORDING-EVIDENCE-AUDIT.md`
- `docs/SESSION-HANDOFF.md`

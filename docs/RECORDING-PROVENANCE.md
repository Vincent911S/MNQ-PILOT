# M1 increment 2: persistent recording provenance

Implemented 2026-09-16 on `feat/recording-provenance`, following checkpoint
`9fbb3dd`. This increment persists the ingress identity added in M1 increment 1
and carries it through recording export, import and replay validation.

## Storage and migration

An additive `print_provenance` table maps each new enriched receipt to its
existing `prints.id`. It stores contract ID, connection ID, local receipt
sequence, UTC app receipt time, provider and event schema version. Print values
and provenance insert in one transaction. A unique connection/sequence constraint
prevents duplicate receipt identities; insertion failure rolls back the print
as well. Equal event timestamps remain allowed with distinct receipt identities.

Legacy print rows are not rewritten or assigned today's active contract. They
remain unknown. Existing account, position, trade and decision storage is
unchanged. Old application versions can still read the original tables; their
newly appended plain prints will also remain unknown to the new exporter.

The app prepares recording storage before contract discovery and subscription.
Standalone enriched Journal writes also ensure it is prepared. Before adding
the table, preparation:

1. Uses SQLite's backup API to copy a consistent committed snapshot, including
   committed WAL content, to `data/backups/<journal>-before-provenance-<uuid>.sqlite`.
2. Runs an integrity check, closes and reopens the backup read-only, and verifies
   its print count against the source.
3. Adds the new table only after verification succeeds. A failed backup prevents
   the schema change. A subsequent schema-creation failure retains the verified
   backup. Reopening an already migrated journal does not create another backup.

Migration and backup are serialized by the journal/app locks. Use one app writer
per runtime database; this is not coordination between multiple app processes.
Large databases may take time and disk space to back up before Connect proceeds.
No worker join or broker request is introduced into this migration.

All implementation and migration tests used disposable databases. Existing user
runtime databases were not opened or migrated during this task. On the next
Connect using this code, its selected shadow journal will be backed up and
prepared automatically. Backups and runtime data remain excluded from Git.

## Export, import and replay

Recording export holds one read-only SQLite snapshot. It produces separate
datasets for each known contract plus a separate unknown-legacy dataset when
needed. The existing dataset selector displays these labeled datasets; no
contract is silently stitched to another. The job retains `dataset_id` for the
existing UI and adds `dataset_ids` listing every produced dataset.

Exports use UTF-8 CSV. Original columns remain `timestamp,price,volume,side`;
additional columns are `contract_id,connection_id,sequence,received_at,provider,
schema_version`. Unknown rows have blank provenance columns. Dataset metadata
includes `contract_id`, `provenance_status` (`recorded` or `unknown`) and the
event schema version. CSV download/re-import preserves identity and print values.
Backtest reports already include dataset metadata, so these fields travel with
the report without changes to strategy evaluation.

Replay/import validation rejects mixed known contracts, mixing known and unknown
rows, incomplete provenance and duplicate/decreasing receipt sequences within a
connection. Plain legacy CSV remains usable and explicitly unknown. A CSV that
previously supplied an ignored `contract_id` column without the other provenance
fields now fails validation instead of implying a verified identity.

Validation does not authenticate an imported file's claims: provenance reflects
the supplied recording metadata, not a provider signature. Unknown datasets are
still permitted for legacy research and must not be reported as a verified
single-contract history. CSV consumers still receive the original `Print`
values; this increment adds validation and lineage, not new trading formulas.

Export remains bounded by the existing two-million-row total limit. Cancellation
or a later group failure may leave already completed datasets available, matching
the existing job cancellation policy. Incomplete temporary files are removed and
the read-only SQLite connection is explicitly closed.

## Recovery

Keep the verified backup alongside the current journal. To inspect or restore,
first use a separate local directory and a copy of the backup; verify integrity
and expected account/recording data there. Tests demonstrate opening such a copy
with Journal and recovering committed account state and legacy prints.

Before replacing a production journal, stop the application and all writers,
preserve the current database and its WAL/SHM files as a separate recovery set,
and restore into a clean destination. Never overwrite a running SQLite database
or combine an older backup with a newer WAL. A pre-migration backup does not
contain receipts or account changes committed after its snapshot; reconcile
those before choosing a rollback. Git rollback alone does not restore runtime data.

## Verification and boundaries

Full offline Windows suite: **201 passed, 0 failed, 0 errored, 0 skipped**
(7.391 seconds), including 12 new tests. Coverage includes committed-WAL backup
and restore, backup failure, atomic duplicate rollback, repeated initialization,
legacy preservation, contract-separated export, import/replay round-trip,
malformed/mixed provenance and live ingress recording after existing freshness
checks. Existing resource-cleanup, cancellation and strategy tests still pass.
No authenticated provider or broker tests ran. macOS execution remains unverified.

No signal, parameter, risk rule, order submission or fill-model change is included.
App receipt time is not the provider's transport receive time. Connection identity
still denotes an app Connect attempt, not each internal WebSocket reconnect.
Explicit gap/epoch records, calendar-aware feature readiness, historical reconnect
recovery and a unified replayable market-state boundary remain M1 work.

Changed files under `MNQ-Pilot/`: `pilot/recording.py`, `pilot/journal.py`,
`pilot/server.py`, `pilot/backtest_jobs.py`, `pilot/feeds.py`, `pilot/historical.py`,
`tests/test_recording_provenance.py`, `tests/test_market_data.py`. Documentation:
this report and status pointers in `CURRENT_ARCHITECTURE.md`,
`MIGRATION_ROADMAP.md` and `MARKET-DATA-FOUNDATION.md`.

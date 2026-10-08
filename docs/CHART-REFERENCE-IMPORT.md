# Importing a TradingView VWAP export

Use this local, offline path only when you have an actual CSV export of the study
values for the exact futures contract you want to display. The importer does not
connect to TradingView, verify that the export came from TradingView, or calculate
missing study values. Confirm the chart's contract, session/anchor, study settings,
interval, and export capture time before import. A continuous-contract symbol and
a specific expiry are distinct; enter the chart's exact source symbol and the
target contract ID explicitly.

From `MNQ-Pilot/`, run the following with your actual file and column names:

```powershell
& ./.venv/Scripts/python.exe -B -m pilot.chart_reference_import `
  --input 'C:\path\to\your-export.csv' `
  --contract-id 'MNQZ2026' `
  --source-symbol 'CME_MINI:MNQZ2026' `
  --settings-id 'session-vwap-settings-20261008' `
  --settings 'source=hlc3; bands=standard_deviation_1' `
  --anchor 'exchange_session' `
  --interval-seconds 60 `
  --captured-at '2026-10-08T14:30:00-05:00' `
  --timestamp-column 'Chart time' `
  --value-column 'VWAP' `
  --upper-column 'Upper 1' `
  --lower-column 'Lower 1'
```

The command shows illustrative values; replace them with the actual chart/export
settings. `--settings-id` is a version label, while `--settings` records the
study inputs and band choices you actually used. All time cells must be ISO 8601 with a UTC offset, such as
`2026-10-08T14:29:00-05:00`. The capture time is the actual time the export was
made, also with an offset. The importer requires explicit unique column names;
bands are optional, but supplied bands must be valid positive values around
VWAP. The CSV must be UTF-8, no more than 8 MiB and 20,000 rows, with strictly
increasing timestamps. It rejects malformed, duplicate, future and nonfinite
rows. It rejects linked input/output paths. Validation and atomic-replace
failures do not replace the current reference.

The importer records every row's `available_at` as its **local import receipt**
time, even if the CSV contains older chart timestamps. It never backdates
historical values to their chart times. This prevents a replay or model from
treating a later export as point-in-time historical evidence. The supplied
`captured_at` records export provenance but cannot prove when a value first
became available to this application. Imported values are observational only;
they do not enable an execution decision or establish provider verification.

Each successful import saves the original CSV, generated reference, prior current
reference (if any), and a manifest containing SHA-256 hashes under the ignored
`MNQ-Pilot/reports/chart-context/imports/` directory. The current
`tradingview-vwap.json` is replaced atomically after validation. Keep these local
archives for audit; re-imports append a new snapshot. The `.import.lock` file
prevents simultaneous imports. If an interrupted import leaves this lock, inspect
the snapshots and current reference before removing it manually.

These files are local evidence, excluded from Git. Do not put credentials or
licensed data into commits. Options-derived gamma context still requires a
separate actual options data source and is not produced by this importer.

# Shared sampling and first live workspace check

## Final capture audit - October 08, 2026, 10:09 HST

The earlier running-capture checkpoint below is superseded for finalization only.
`MNQ-Pilot/reports/orderflow/orderflow-20261008T191242Z-78a5f395/FINAL.json`
reports archived / duration_limit at 19:42:43.728768 UTC, acknowledged subscriptions
and broker orders disabled. The original 319,257,002-byte receipt file has SHA-256
`20b639947ff6fbb23857dfc9c623f937918b4608877fa8bf823f274f1915a173`.
Independent streaming hash/count verification matches the final manifest:

| Receipt kind | Count |
| --- | ---: |
| Trade | 70,240 |
| Quote | 30,672 |
| Depth | 502,820 |
| Total | 603,732 |

Depth phases: 2,893 pre-ack and 499,927 post-ack. The existing pipeline's full
read-only audit completed successfully: one accepted source, zero excluded or
invalid, one observed session and no blockers. This verifies source identity,
local sequence/availability, capture scope, final bytes/count and received trade
volume conservation. Local audit output is retained at
`MNQ-Pilot/reports/orderflow-build/final-capture-audit-20261008.json` (ignored).

The dashboard independently reports complete archived bytes and verified final
integrity, zero conservative timestamp projections, and the same source hash.
Depth remains `invalid / LOCKED_OBSERVED_BOOK`. No depth policy was weakened.
The source predates the new transport-group provenance; group atomicity cannot
be inferred or backfilled. Acceptance here is for preserved exploratory evidence,
not full-session/exchange continuity, usable depth factors or model promotion.
No source data was rewritten, no new campaign/model fit was run, and no holdout
was consumed. This evidence-only checkpoint changes documentation; previous
test results remain 1,042 Python and 73 JavaScript passing, macOS untested.

Final Windows verification: **1,042 Python passed / 0 failed / 0 errored / 0 skipped**;
**70 JavaScript passed / 0 failed / 0 skipped / 0 cancelled**. Desktop and 390px
mobile visual checks passed. macOS untested; Actions remain manual-only.

Checkpoint: October 08, 2026, 09:23 HST; branch `codex/orderflow-neural-workspace`, parent `011ecf6`.

## Implemented

- Versioned shared first-trade-receipt-per-minute sampling for dataset and shadow.
  Exact sample hashes match across polling cadences. Gap/staleness exclusions
  retain reasons and receipt identities; legacy artifacts remain unchanged.
- Shadow freshness uses the clock after replay and before each scored observation.
  Catch-up data cannot become a fresh score merely because it was just read.
- Live reader fixes: freeze each poll's initial byte boundary, capture default
  availability time after the file stat, defer concurrent appends and preserve
  partial/future/budget diagnostics. Explicit replay clocks stay deterministic.
- Offline actual TradingView VWAP CSV importer with explicit contract/settings,
  receipt-time availability, immutable source/prior archives and atomic current
  reference replacement. Historical imports do not become current by import time.
- Collapsible integrated readiness panel distinguishes available evidence,
  invalid depth, pending research, promotion approval and provider certification.
  It cannot authorize orders or mark the whole build accepted.

See [sampling contract](CONFLUENCE-RESEARCH.md) and
[actual export workflow](CHART-REFERENCE-IMPORT.md).

## Live evidence and exact remaining depth issue

The user started the market-only collector. Capture:
`MNQ-Pilot/reports/orderflow/orderflow-20261008T191242Z-78a5f395/`.
Contract `CON.F.US.MNQ.Z26` / `MNQZ6`. Trades, quotes and depth are received.
At 19:21:18 UTC the corrected local API was LIVE with a complete consumed prefix,
10 candles and 18,133 accepted trade receipts; no gap/invalid trade issues.
Browser verification shows advancing candles/profile. This is prefix evidence,
not final capture integrity or complete broker trade-management certification.
The collector is still running at this checkpoint; leave it undisturbed and audit
its FINAL manifest after it stops normally.

Depth remains invalid under the existing empirical policy:
`LOCKED_OBSERVED_BOOK`. Raw line 69,986 / depth sequence 58,947 updates the ask
at 30,893.50 to quantity 4 while the observed bid is also 30,893.50. The next
line/sequence deletes that bid, restoring a 0.25-point spread. Both have receipt
time 19:15:51.756239Z; source event times differ by two microseconds. Direct
EmpiricalDepthObserver replay reproduces the workspace outcome. An existing
regression explicitly requires the invalid latch to survive a later level repair.
No depth policy was relaxed, no update dropped and no side/quantity fabricated.

The diagnostic consumed 36,928,236 bytes / 70,014 records, prefix SHA-256
`95883842118e0277b8ae0caac63dcd04e17bc945c99329812ab3a38d383e823d`.
Original recording bytes remain unchanged. Provider atomic batch semantics are
not established by matching receipt times. The
[official ProjectX realtime documentation](https://gateway.docs.projectx.com/docs/realtime/)
describes GatewayDepth fields and subscription but does not specify an atomic
batch contract in that page (reviewed October 8, 2026). Future transport-group
provenance is a diagnostic step, not permission to bypass the invalid latch.

Future collector launches now record a versioned local GatewayDepth message ID,
zero-based element index and count on every depth receipt, explicitly labeled
`local_transport_group_not_exchange_atomicity`. Existing sequence, payload, phase,
timestamps and whole-batch event limits are unchanged. The active capture predates
this metadata; it was not restarted and is not retroactively backfilled.

## Research evidence and remaining acceptance

New v2 campaign `campaign-20261008T191302Z-17ce8ff9` reuses the preserved prior
Practice market archive explicitly: 54 labels, zero v2 policy rejections, one
censored ending, one research session. Still insufficient for the 15-session
minimum. No model fitted/selected or holdout consumed. Old campaigns and source
bytes are unchanged; reprocessing is not new independent evidence.

Shared sampling software parity is now tested, but actual delivery freshness and
required-feature readiness remain stricter in shadow than missing-value research.
Fresh forward evidence, realistic account evaluation, actual external study/
options sources, approved model/strategy geometry and complete provider-managed
Practice entry/protection/exit/recovery are outstanding. Full TradingView feature
parity is not claimed. No live model promotion or Practice activation occurred.

## File ownership

Changes cover confluence observation/dataset/research/shadow/status/pipeline,
orderflow_service, chart_context and chart_reference_import, buildout_readiness,
orderflow workspace HTML/CSS/JS and their focused regression tests. Documentation
includes this report, CONFLUENCE-RESEARCH, CONFLUENCE-PIPELINE,
CHART-REFERENCE-IMPORT, SESSION-HANDOFF, CURRENT_ARCHITECTURE,
MIGRATION_ROADMAP and ORDERFLOW-NEURAL-WORKSPACE. Runtime evidence/screenshots remain
ignored. Strategy, risk, order logic, prior databases and prior runs are unchanged.

### Exact changed files

- `MNQ-Pilot/dist/orderflow-workspace.css`
- `MNQ-Pilot/dist/orderflow-workspace.html`
- `MNQ-Pilot/dist/orderflow-workspace.js`
- `MNQ-Pilot/pilot/buildout_readiness.py`
- `MNQ-Pilot/pilot/chart_context.py`
- `MNQ-Pilot/pilot/chart_reference_import.py`
- `MNQ-Pilot/pilot/confluence_dataset.py`
- `MNQ-Pilot/pilot/confluence_observation.py`
- `MNQ-Pilot/pilot/confluence_pipeline.py`
- `MNQ-Pilot/pilot/confluence_research.py`
- `MNQ-Pilot/pilot/confluence_shadow.py`
- `MNQ-Pilot/pilot/confluence_status.py`
- `MNQ-Pilot/pilot/orderflow_collect.py`
- `MNQ-Pilot/pilot/orderflow_service.py`
- `MNQ-Pilot/tests/test_buildout_readiness.py`
- `MNQ-Pilot/tests/test_chart_context.py`
- `MNQ-Pilot/tests/test_chart_reference_import.py`
- `MNQ-Pilot/tests/test_confluence_observation.py`
- `MNQ-Pilot/tests/test_confluence_pipeline.py`
- `MNQ-Pilot/tests/test_confluence_shadow.py`
- `MNQ-Pilot/tests/test_orderflow_transport_batch.py`
- `MNQ-Pilot/tests/test_orderflow_workspace.js`
- `docs/CHART-REFERENCE-IMPORT.md`
- `docs/CONFLUENCE-PIPELINE.md`
- `docs/CONFLUENCE-RESEARCH.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/ORDERFLOW-NEURAL-WORKSPACE.md`
- `docs/ORDERFLOW-PARITY-LIVE-CHECK.md`
- `docs/SESSION-HANDOFF.md`

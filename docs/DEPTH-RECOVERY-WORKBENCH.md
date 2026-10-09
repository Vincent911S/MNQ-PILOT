# Depth recovery investigation and local operating workflow

October 8, 2026, Pacific/Honolulu. Branch `codex/orderflow-neural-workspace`,
parent `3712e2a`. This checkpoint preserves strategy, risk and broker behavior.

## Investigation result

The finalized capture `orderflow-20261008T191242Z-78a5f395` contains 603,732
receipts, including 502,820 depth updates. Its unchanged receipt SHA-256 is
`20b639947ff6fbb23857dfc9c623f937918b4608877fa8bf823f274f1915a173`.
The audit conserved all 91,334 received trade contracts across 70,240 trades.

A separate diagnostic replay using the already-declared absolute-volume,
zero-delete/reset-clear hypothesis continued after the production observer's
fault solely to inspect later evidence. Of 412,641 book mutation steps, 92 were
one-sided startup, 412,548 were two-sided/unlocked, and one was locked. None was
crossed. That single lock was depth receipt 58,947 (raw line 69,986), when an ask
at 30,893.50 equaled the observed bid. Receipt 58,948 deleted that bid and restored
the spread. Both had local receipt time 19:15:51.756239 UTC. No later lock or cross
was observed in the complete recording under that hypothesis.

This establishes the immediate cause of the persistent UI fault: the empirical
observer intentionally latches the first locked book. It does **not** establish
that the provider updates were one atomic message. The recording predates group
metadata, and coincident receipt timestamps cannot replace missing provenance.
The [official ProjectX realtime documentation](https://gateway.docs.projectx.com/docs/realtime/)
describes depth messages but does not establish snapshot completion or exchange
atomicity (reviewed October 8). No strict policy or recorded input was relaxed.

The local diagnostic is retained under
`MNQ-Pilot/reports/orderflow-build/depth-lock-investigation.json` and excluded
from Git. It is not a research feature source or permission to revive the book.

## Integrity repairs and recovery contract

- New `DepthTransport` checks local depth sequence, receipt clock and acknowledgment
  progression independently of the book adapter, including after the adapter has
  latched invalid. Previously that adapter could stop consuming later receipts,
  hiding a subsequent depth sequence gap from workspace validation.
- When recorded, transport message IDs, element indexes/counts and receipt/phase
  consistency must remain continuous. Mixed legacy/grouped provenance, reused or
  missing groups, interleaving and invalid metadata are rejected. Legacy captures
  remain explicitly ungrouped; their timestamps never create synthetic groups.
- A live file can end temporarily midway through a recorded group. Depth values
  remain unavailable until the group completes. Finalized incomplete groups fail
  archive, audit and dataset checks, including explicit dataset boundaries.
- Direct workspace trade/quote calls and receipt replay enforce the same grouping
  boundary. Session/calendar rollover cannot clear an invalid depth connection.
- The UI retains the first fault's receipt/time and gives the operator a recovery
  action. Transport faults themselves report invalid/recovery-required state.
- Recovery remains a fresh market-only connection with a new identity, empty book,
  acknowledgment and the existing two-sided observation/freshness requirements.
  No automatic reconnect, same-epoch repair, broker access or order retry was added.

Feature version is now `orderflow-workspace-v2-depth-integrity`. Old datasets,
reports and models retain their original versions; the existing shadow validator
rejects legacy feature versions. Historical outcomes are never rewritten.

The fresh user-started run `orderflow-20261009T031646Z-542aca2c` supplies actual
transport groups. At the live check it reached empirical depth READY with 60
displayed levels, 4,926 completed groups and no first fault. Browser verification
also showed READY at 5,116 groups. This verifies fresh-connection empirical
recovery, not synchronized exchange completeness or guaranteed uninterrupted
operation. Its final integrity audit is now complete, as recorded below.

### Final fresh-capture verification - October 8, 17:54 HST

The capture stopped normally at 17:46:48 HST with `duration_limit`. Full audit:
1 accepted / 0 excluded / 0 invalid; no blockers. All 197,139 receipts comprise
17,377 trades, 14,998 quotes and 164,764 depth records. The 126,998,583 original
bytes match FINAL SHA-256
`3de65ab874856fd20da69b1e45a6bdc562b532289454bc80827983d16ad774f4`.
Trade volume of 20,377 is conserved across the received-session profile and
every footprint. Identity/sequence/availability and transport groups pass.

The finalized workspace reports `archived` / `finalized_bytes_verified` and
empirical depth READY: 18,564 complete groups, zero pending elements, 60 levels,
no first fault and no recovery required. There are no rejected trade receipts,
observed trade-silence flags or conservative timestamp projections. No account
orders were enabled. The original recording and prior faulty capture are intact.

Local evidence (excluded from Git):
`MNQ-Pilot/reports/orderflow-build/fresh-depth-final-audit.json` and
`fresh-depth-final-workspace.json`. This closes final archive acceptance for this
bounded recovery run, not exchange snapshot/atomicity or broker certification.
The new archive covers futures session 2026-10-09; no new labeled campaign was
run during final verification. No test rerun for this documentation-only update.

## Use the integrated app

From the `MNQ-Pilot/` application folder:

| Task | Windows launcher | Behavior |
| --- | --- | --- |
| Open charts and evidence | `View-Flow-Workspace.cmd` | Local read-only workspace on port 18770. Keep its console running. |
| Record a new session | `Collect-Orderflow-Research.cmd` | Enter credentials locally; bounded market-only collection, no accounts/orders. |
| Select archives / research / imports / shadow | `Research-Workbench.cmd` | Guided choices below; never auto-selects or promotes a model. |

macOS equivalents are named `*-macOS.command`; run them with `bash`. macOS has
not been tested. If a dashboard already owns port 18770, use that instance;
do not kill unrelated applications or the collector to open another dashboard.

The workbench offers explicit multi-archive selection for read-only audit or an
immutable campaign. Costs remain $0.75 commission and $0.50 slippage per side per
MNQ, with at most 500 trials and 15 distinct labeled futures sessions required.
Incomplete captures cannot be selected as finalized evidence; malformed finalized
evidence is rejected by the existing audit, not silently skipped.

Actual TradingView CSV imports request contract, symbol, timestamp, study settings
and source columns and reuse the existing validator/archive handling. This is
not an automatic TradingView study feed. No callable TradingView MCP capability
was available during this continuation; no external values were fabricated.

Shadow observation requires an explicit existing model artifact and exact market
run ID. The existing artifact/version/contract/freshness checks apply, with a
five-minute bound. No missing model is replaced with a demo or auto-selected model.

The dashboard's Local workflow section describes these actions. Research and
Practice evidence remain visibly separate; no browser control arms execution.

## Research outcome and acceptance limits

The first finalized capture produced 30 completed 60-second trade-markout labels,
one censored ending and no policy rejections. Campaign
`campaign-20261009T031437Z-2755dc07` retained its audit/dataset/report and stopped
as insufficient data: one labeled session, 14 additional sessions required.
It used the pre-repair feature version; reprocessing under v2 adds no independent
market evidence. No model was fitted, selected or promoted and no holdout consumed.
Trade markouts are not fills, backtest account P&L or evidence of profitability.

The completed v2 verification campaign `campaign-20261009T032920Z-b6d494e6`
again audited 1 accepted / 0 excluded / 0 invalid source and produced 30 labels
from one session. It stopped correctly at insufficient data, with 14 additional
sessions required. Dataset SHA-256:
`e2f3e49401733df8321e296a61480d4e879512eab65db44bbb58ec8028c20f0a`.
This validates the new pipeline end to end without fitting or consuming holdout.

Usable now: local charting/drawings, recorded/live candles, trade footprint/profile,
guarded empirical depth, archive audits, guided research/imports and a guarded
shadow workflow. Full autonomous neural Practice trading is **not accepted**.
Remaining gates: independent multi-session research
and forward evaluation; actual external VWAP/options references where required;
explicit model/entry-exit promotion; provider-managed Practice lifecycle evidence
and exact local account arming. Full TradingView tool parity and macOS support are
not claimed. The [chart matrix](CHART-TOOL-PARITY.md) lists advanced tools still
outside the delivered toolkit.

## Verification

Windows full suite: 1,064 passed, zero failed/errored/skipped. Frontend: 74 passed,
zero failed/skipped/cancelled. A further 32 targeted version/shadow/receipt tests
passed after setting the new explicit feature version. All 502,820 legacy depth
receipts also passed the new independent continuity checks with their original
hash unchanged. Browser verified live depth, pipeline insufficiency and the new
workflow guidance without console warnings/errors. Actions remain manual-only.

Changed software: `depth_transport.py`, `orderflow_workspace.py`,
`orderflow_service.py`, `confluence_dataset.py`, `confluence_pipeline.py`,
`research_workbench.py`, Flow HTML/JS, four Flow/workbench launchers,
`test_depth_transport.py`, `test_research_workbench.py`, `test_chart_runtime.js`.
Documentation: this report, handoff, architecture, roadmap and buildout status.
No credentials, recordings, runtime databases or generated research artifacts
are published. No merge or history rewrite.

# Offline confluence campaign pipeline

Current multi-session collection/evaluation gates and the raw-corpus capacity
constraint are recorded in [MULTI-SESSION-VALIDATION.md](MULTI-SESSION-VALIDATION.md).
The two market-only captures cover futures sessions 2026-10-08 and 2026-10-09;
the historical one-session checkpoints below remain preserved evidence, not the
current corpus inventory.

For the normal local workflow, run `Collect-Orderflow-Research.cmd`, then
`Analyze-Orderflow-Research.cmd` after capture finishes. The analyzer audits the
newest market capture only and never silently falls back past incomplete or failed
evidence. It uses the declared exploratory assumptions of $0.75 commission and
$0.50 slippage per side per MNQ, at most 500 trials and at least 15 research
sessions. Both launchers leave all prior evidence intact. The corresponding
macOS `.command` files should be invoked with `bash`; macOS remains untested.
Combining multiple explicit captures still uses `--input` as documented below.

The pipeline connects explicitly selected, finalized captures to the existing
research method. It never logs in, collects market data, submits orders, changes
strategies, lowers support requirements or promotes a model. Account outcomes
from an optional Practice source are not used as research labels or certification.

## Evidence audit

`audit_sources(source_dirs, allow_practice=False)` is read-only. Inputs must be
explicit existing `orderflow-...` directories with their original plan, contract,
receipt file and final manifest. Preserved `practice-run-...` directories require
explicit `allow_practice=True`; they remain historically exposed, exploratory
market evidence even when their broker run ended in review-required status.

The audit verifies final receipt byte hashes/counts, source-code hash metadata,
contract/connection/epoch identity, monotonic conservative availability, the
recorded creation/finalization interval, local sequence continuity and exact
received-volume conservation. Every completed/current footprint is checked before
it can age out of retained chart history; session totals are checked against the
full received-session profile. Bounded rolling-window or displayed-footprint
retention does not change the conserved source volume.

Order-flow captures also require an explicit market-only plan, MNQ tick geometry,
declared duration/event limits, acknowledged subscriptions and a normal bounded
stop. An intact capture with rejected/unacknowledged subscriptions or an abnormal
stop is retained as excluded. Its data cannot silently enter the dataset. Missing,
malformed, incomplete, oversized, changed, linked or identity-inconsistent evidence
is retained as invalid and blocks the whole campaign. Duplicate sources and
repeated connection identities cannot manufacture independent evidence.

Acknowledgment is separate from received event evidence. Each source reports its
observed quote/depth counts, missing event kinds and empirical depth status. A
trade-only capture may support exploratory trade-feature research; it never
establishes synchronized depth, provider verification or full-session coverage.

The pipeline preserves original receipt bytes and timestamps. Older recordings
whose processing timestamp precedes an event use the shared, explicitly labeled
conservative replay cutoff: maximum original processing/event/receipt time, with
provider event leads above one second rejected. This does not claim original
runtime replay parity. Labels still require subsequent, causally available prints.

## Campaign orchestration

`run_campaign(source_dirs, *, commission_per_side_usd,
slippage_per_side_usd, max_trials=500, seed=1729,
reports_root=MNQ-Pilot/reports, allow_practice=False, campaign_id=None)` creates
one exclusive `campaign-<UTC timestamp>-<8 hex>` directory under
`reports/confluence-pipeline/`. It retains a hashed plan, audit, shared dataset
and hashed result. Invalid/failed/excluded evidence is retained; existing outputs
cannot be overwritten.

The shared dataset builder supplies the existing 60-second subsequent-trade
markout labels, censoring and provenance. The existing research runner receives
the fixed **15 distinct labeled futures-session minimum**, explicit costs,
declared trial bound and preserved local holdout registry. No automatic threshold
or method adjustment occurs. Observed trade sessions in an audit are distinguished
from sessions that actually supply completed labels. Fifteen sessions are a
support guard, not a statistical-independence or edge claim.

All accepted source manifests and receipt hashes are rechecked after the audit,
after dataset construction, immediately before evaluation, and after evaluation.
Mutation blocks/fails the campaign while leaving its artifacts intact. Source
mutation after evaluation does not erase an already consumed holdout. Inspect
the failed campaign before considering any existing research artifact usable.

Research output goes to `reports/confluence/<campaign id>/` for the existing UI.
The holdout registry remains at `data/confluence-holdouts/` adjacent to the reports
root. Preserve it; using a different workspace is not a new independent holdout.
No completed labels produces an insufficient-data campaign without model fitting.
Insufficient sessions produces the existing insufficient-data research report.

The audit reads receipt files incrementally, one source at a time. Limits include
100 explicit sources, **8 GiB combined raw receipts**, **512 MiB per source**, two
million receipts per source, 32 session identities per source and bounded JSON
lines/manifests. The compact derived dataset retains its separate **512 MiB**
encoded limit and **500,000 accepted plus rejected observations**. Remaining
derived byte/row budgets are enforced during each source's extraction, before
accumulation. Python object overhead is additional; 512 MiB is an encoded-evidence
bound, not a process-RAM promise. Raw corpora are never loaded wholesale.

Campaign plans record these resource limits. Hash/identity/duplicate checks,
source revalidation before/after dataset construction and evaluation, original
receipt preservation and holdout rules remain unchanged. No persistent cache or
new shard trust boundary is introduced: the existing streaming reader provides
bounded source processing. [Scaling verification](RESEARCH-CORPUS-SCALING.md).

## UI status contract

`pipeline_status(reports_root=MNQ-Pilot/reports, campaign_id=None)` performs no
writes or research. It selects the latest campaign when no ID is supplied and
checks the result, plan, audit and research-report hash bindings. Invalid bindings
return `status: invalid`; unfinished campaigns return `status: incomplete`.

Its compact projection contains `schema_version`, `campaign_id`, `status`,
`source_counts`, `eligible_sessions`, `required_sessions: 15`, `observations`,
`sessions_remaining` when available, `blockers`, `result_sha256`,
`execution_authorized: false` and `promotion_eligible: false`.
`research_report` is either null or `{status, reason, report_sha256}`. Private source
paths, account reports, weights and full trial ledgers are not exposed in this
projection. Hashes establish content integrity, not external authenticity. Status
does not continuously re-audit potentially changed source files.

From `MNQ-Pilot/`, with explicit finalized directories:

```text
python -B -m pilot.confluence_pipeline --input reports/orderflow/orderflow-YYYYMMDDTHHMMSSZ-12345678 --commission-per-side-usd 0.75 --slippage-per-side-usd 0.50 --max-trials 500
```

Add `--audit-only` for read-only source validation. Add `--allow-practice` only when
explicitly selecting preserved Practice market receipts. Neither flag can arm an
account. The costs above are explicit research assumptions, not a provider fee
claim. The CLI has no authenticated-collection option.

## Verification and limitations

Thirteen synthetic tests cover audit volume/identity, missing event kinds,
finalization/hash/count/partial-line failures, unsuccessful-source exclusions,
combined bounds, duplicate inputs, source mutation before evaluation, immutable
outputs, read-only status, report tampering, Practice opt-in, link rejection,
fixed 15-session invocation, honest insufficiency, latest-capture selection without
fallback, and missing-capture rejection before research. Real preserved Practice
evidence was independently audited at 35,662 receipts / 42,973 contracts with
matching final hash, one session and 27 conservative timestamp projections.

New campaigns use the shared v2 causal receipt policy described in
[CONFLUENCE-RESEARCH.md](CONFLUENCE-RESEARCH.md). They retain exact rejected sample
identities/reasons and exclude all post-silence epoch samples. Poll cadence does
not select a different feature prefix. Successful research campaigns require
`fresh_forward_receipt_policy_evaluation_required`; implementing the shared
policy is not fresh forward evidence or model promotion. Historical v1 campaigns
retain their original policy limitations and bytes. Research sessions still mean
sessions with completed exploratory labels, not statistical independence.

The additional v2 campaign `campaign-20261008T191302Z-17ce8ff9` reproduces 54
labeled rows / one session / one censored ending / zero policy rejections from
the same unchanged archive. No model fitted or holdout consumed. The source hash
remains `ba86ae99d0f5c5483100fb0dddcac0c4f7e63080f6c43f67ee3a79162b5b0810`.
Its new policy/provenance produce a distinct dataset digest; that does not add
independent market evidence or release any previously consumed holdout.

Actual offline campaign `campaign-20261008T121012Z-66e4ba33` preserved the selected
Practice archive unchanged and returned `insufficient_data`: 54 observations,
one research session, 14 additional distinct labeled sessions required. No model
was fitted/selected and no holdout was consumed. The campaign and research report
hash bindings pass the read-only status projection.

The current preserved source offers only 54 completed observations from one
session. It cannot justify a selected model or a trading-performance claim.
Fresh finalized sessions, later frozen-model shadow evidence, explicit promotion
review and provider-managed Practice certification remain separate requirements.

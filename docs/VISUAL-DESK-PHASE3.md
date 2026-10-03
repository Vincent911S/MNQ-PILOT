# Visual Trading Desk Phase 3 / M7 - bounded supervised research

Authorized October 2, 2026 HST under VISUAL-TRADING-DESK-PLAN.md.
Baseline: clean, synchronized `36e7b125b3c361bcd715087e6aa6ceff3bf51612`.
Branch: `codex/visual-desk-phase3`. Status: implemented and offline-accepted; private publication and all four Windows/macOS CI jobs verified.
Architecture/integration review requires Astra Medium; scoped implementation uses Sol.

## Ownership and authority

The legacy adaptive loop continues to own its existing local-paper behavior.
M6 owns offline experiments, chronological evaluation and the preserved holdout
registry. M7 owns bounded explanatory research jobs, news observations and typed
hypotheses. It cannot edit either system, consume final holdouts automatically,
change strategy/risk settings, arm entries, promote itself or access broker tools.
M4 remains observational. No existing runtime database migration is included.

The slow research process is explicitly started separately. App and market
callbacks never start or wait for model inference, news retrieval or M6 jobs.
The dashboard only reads bounded status/results. Creating or opening the dashboard
must not create research stores, start services, send data or enable a model.

## Jobs, evidence and budgets

Use an independently owned/versioned SQLite store under ignored `data/`, with
explicitly closed connections and short transactions. Job inputs and terminal
outcomes/failures are retained, with IDs, timestamps, input/output hashes,
model/prompt/config versions and availability cutoff. Claims/budgets are persisted
before dispatch so restarting cannot reset daily usage or duplicate a claimed job.
Only one job is active; queue/bytes/source/item/call/token limits are explicit.
Late completions cannot overwrite timeout/cancel/failure. Recovery retains uncertain
jobs rather than blindly replaying them. Storage failure prevents publication.

Job types: news assessment, post-session review and experiment proposal. Schedules
are user-configured UTC times/cadences. A nightly job is not evidence that a CME
session actually ended; no new calendar or holiday assumptions are introduced.
Resource and eligibility failures remain visible. Restart, timeout and cancellation
must be tested on Windows and macOS where available.

## News provenance and interpretation

Configured allowlisted public HTTPS RSS/Atom feeds provide bounded publisher
headlines/summaries and source links. No arbitrary internet crawler, paywall bypass,
article-link fetching, credential access or network tool supplied by an article.
Use finite polling intervals, per-source daily quotas and bounded failure backoff.
No service is enabled by default. Source availability and entitlements are explicit.

Record source/entity identity, URL, publisher timestamps when known, first receipt,
content hash/version and linked revisions/retractions. Receipt time is the actual
completed retrieval time, never the publisher's historical time. Material cannot
be available before first receipt or a later declared publication/update timestamp.
Unknown timestamps remain unknown. Historical queries retain only versions available
by their cutoff; later corrections cannot rewrite past observations.

Deduplicate repeated content and preserve syndication/source grouping. Exact-content
matching is not a claim to solve semantic syndication. Configured entity mappings
must not guess ambiguous ticker words or infer index moves from an individual
headline. Assessments separate reported facts, attributed claims and interpretation,
with supporting/contradictory evidence, horizon, uncertainty and stale/unavailable
status. Direction is qualitative research context, not a calibrated probability.
Phase 2 technical balance stays separate and unchanged.

## Model and source activation gates

Implementation is authorized; paid service activation or disclosure of private
trading records is not. Default model/news configuration stays disabled unless
separately selected and enabled. A local Ollama JSON adapter is the initial optional
integration, alongside deterministic fake transports only in tests. No installation,
model download or real inference is performed by routine acceptance tests.

A loopback address alone does not prove local inference: activation requires the
operator to use a locally installed model with cloud disabled. Reject known cloud
model/config choices. Bounded child-process deadlines protect this application;
client cancellation does not prove a model server stopped computing. Timeout or
uncertain model completion stops further model dispatch pending explicit review,
without refunding reserved budgets or automatically retrying.

Model/source text is untrusted. Strict typed validators reject unknown action fields,
invalid enums, unknown/unavailable citations and oversized/nonfinite output. A valid
schema is not proof a statement is true; factual/semantic quality remains a review
gate. Model output is never evaluated as Python, a shell command or filesystem path.

The adapter follows [Ollama generate](https://docs.ollama.com/api/generate) and
[structured-output documentation](https://docs.ollama.com/capabilities/structured-outputs):
nonstreaming JSON is parsed and validated locally. Candidate official macro source
catalogs are [Federal Reserve RSS](https://www.federalreserve.gov/feeds/feeds.htm)
and [BLS RSS](https://www.bls.gov/feed/). These references do not mean either feed
has been activated, nor do macro feeds provide complete company/sector coverage.

## M6 and dashboard integration

Import only explicitly selected M6 reports with verified report content hashes and retained dataset identity
and known availability. Imported summaries distinguish independent hypothetical
outcomes from account simulation. Do not filter an account report into invented
as-of metrics; reject evidence containing unavailable/future outcomes instead.
Use an immutable bounded summary in model jobs, with the report's identity/hash.

A proposal contains hypothesis, rationale, falsification criteria and an evaluation
plan. Registration for M6 evaluation is an explicit local human action, preserving
proposal/input/model hashes. The existing M6 evaluator retains its own signal,
fill, risk, chronology, leakage and holdout rules. Dataset/config paths come from
trusted user CLI input, never an LLM response. No automatic production promotion.

`GET /api/supervision` reads bounded status/jobs/news/proposals/reviews. Current
research context is separate from selected archived trading frames. The master
desk shows service disabled, stale, failed and pending-review states honestly;
no fictional AI activity or combined technical/news sentiment percentage.

## Verification and delivery

Offline fixtures and mock transports cover availability, revisions, duplicates,
conflicts/ambiguity, stale/outage/injection cases, budgets across restart, concurrent
claims, timeout/recovery, immutable evidence, M6 input integrity and no promotion.
Retain all previous strategy characterization and resource-cleanup tests. Browser
checks cover disabled/ready/error/archived separation. Run the complete Python
suite plus JavaScript tests, publish the feature branch without merge, verify exact
commit Windows/macOS CI, update handoff and report limitations. Stop before Phase 4.

## Operator workflow (services remain disabled)

Run commands from `MNQ-Pilot/`, using the local environment's Python. Windows
uses `./.venv/Scripts/python.exe`; macOS uses `./.venv-macos/bin/python` after
platform setup. Configuration, inputs, reports and databases belong under ignored
`data/` or `reports/`, never in Git. Do not point the supervisor at an existing
market, journal, Practice or M6 database.

- `python -B tools/run_supervisor.py status` is read-only; a missing store remains
  missing and reports disabled.
- `python -B tools/run_supervisor.py init` explicitly creates the separately owned
  disabled `data/m7-supervisor.sqlite` store.
- `python -B tools/run_supervisor.py configure data/m7-config.json` applies explicit
  local configuration. This does not start a background service.
- `python -B tools/run_supervisor.py serve` runs the opt-in standalone scheduler.
  The dashboard never invokes this command. Stop the console with Ctrl+C; inspect
  status and any uncertain job before restarting or clearing a model lock.
- `python -B tools/run_supervisor.py poll-source data/m7-source.json` performs one
  explicitly configured bounded source poll. Article links are not fetched.
- `python -B tools/run_supervisor.py import-m6 reports/selected-report.json --cutoff
  2026-10-02T20:00:00Z` imports a whole verified report summary. Use the actual
  relevant cutoff; the example date is not an authorization to backdate evidence.
- `enqueue`, `run-once` and `register-proposal` support deliberate single-job
  operation and human-selected M6 handoff. Registration is not evaluation,
  holdout consumption, promotion or a changed strategy.

Default resource settings are 12 jobs, 8 model calls and 16,384 reserved model
budget units per UTC day, 60 seconds per job, 100 pending jobs, 256 KB input and
64 KB output. Input/output reservations bound application dispatch; they are not
an independently enforced model-server compute or billing cap. Public feed polls
are no more frequent than 15 minutes, at most 48 calls per source per UTC day,
with explicit source/item/byte limits and bounded failure backoff. The UI reads
at most 20 records per category and polls only current context every 15 seconds.

A local model must already be installed and genuinely configured for local-only
inference. This phase does not install Ollama, download weights, enable cloud
inference or select a paid service. Model descriptor hashes identify the recorded
adapter/name configuration; they do not establish immutable model-weight identity
for a mutable local tag. Preserve actual input/output evidence and independently
pin/record weights before making reproducibility claims.

Publisher metadata is incomplete and can be wrong. Missing event timestamps are
unknown; entity mappings and qualitative direction are research context. Feed
selection, model quality, source coverage and authenticated-provider validation
remain explicit setup/acceptance gates. No profitable edge is established.

## Acceptance results and remaining limits

Local Windows Python 3.12.10: **715 passed / 0 failed / 0 errored / 0 skipped**.
JavaScript VM integration: **4 passed / 0 failed / 0 skipped**; syntax and
whitespace checks passed. Synthetic desktop/390px phone browser checks verified
disabled/populated/error states, source and claim links, no horizontal overflow,
archive separation and no console errors. Evidence is kept locally under ignored
`reports/phase3-qa/`; none of these synthetic reports/databases are published.

Coverage includes duplicate/corrected/retracted news and unknown dates; ambiguous
entities and conflicting citations; unsafe source/output rejection; restart-safe
budgets and one-worker claims; stale/uncertain/late results; spawned-child timeout
and large-response cleanup; registry-frozen reports; once-per-day review scheduling
across advancing clocks; no-lookahead job/results; source staleness independent of
display caps; M6 registration without evaluation/promotion; and read-only App/UI
isolation. Final inspection also corrected Windows UTF-8 punctuation handling.

The original 678-test suite remains included. No trading/strategy/risk/order,
legacy adaptive or approved quant-method behavior changed. No runtime migration,
broker call, Practice order, paid service, model download, real inference or
real feed retrieval occurred. Only new isolated synthetic fixture stores were used.

Remaining limits:

- Source availability/coverage and actual model factual quality are unverified.
  Schema-valid output is still untrusted and needs review. No live scanning is
  running by default. Locally pin model weights and verify cloud is disabled
  before sending selected private research summaries to a local inference service.
- News is publisher headline/summary metadata, not full article access. Story groups use normalized titles; window deduplication requires matching title
  and summary, preserving different/conflicting summaries under the same headline.
  This is neither semantic deduplication nor proof of independent confirmation. Missing event times stay unknown. Default freshness
  is 24 hours, with explicit per-job bounds; this is not a calibrated market-impact
  horizon. Mixed/conflicting coverage and the selected source universe remain visible.
- DNS answers are checked for public destinations, including allowlisted redirects,
  but TLS connections are not pinned to those resolved addresses. Use trusted public
  publisher feeds; a DNS rebinding race is a residual limitation.
- Daily token reservations estimate prompt/output usage; they cannot certify actual
  tokenizer usage or server compute. An uncertain model timeout/recovered claim
  locks later dispatch until explicit operator review/reset. Stop/restart never
  silently refunds budgets or replays uncertain jobs.
- UTC schedules do not infer session close/holidays. A missed job's absolute deadline
  expires; no catch-up research is disguised as timely. A given daily schedule name
  keeps its first frozen input. Config changes do not rewrite a claimed daily job.
- Hashes detect content changes and retain lineage; they do not authenticate an
  external report or independently re-hash the original M6 dataset at import.
  M6 reports retain separate independent/account metrics. Registration preserves
  the full hypothesis/plan/provenance and requires a human-selected M6 evaluation;
  no evaluator or holdout runs automatically.
- As-of reads filter evidence/results and job state by availability. Configuration
  and whole-UTC-day budget totals are explicitly current operational metadata,
  not reconstructed decision-time inputs. The dashboard never overlays this service
  as historical trading evidence. No macOS GUI or real-provider result is claimed.

## Exact changed files

- `MNQ-Pilot/pilot/news_context.py`
- `MNQ-Pilot/pilot/research_supervisor.py`
- `MNQ-Pilot/pilot/server.py`
- `MNQ-Pilot/tools/run_supervisor.py`
- `MNQ-Pilot/dist/desk.js`
- `MNQ-Pilot/dist/index.html`
- `MNQ-Pilot/dist/style.css`
- `MNQ-Pilot/tests/test_news_context.py`
- `MNQ-Pilot/tests/test_research_supervisor.py`
- `MNQ-Pilot/tests/test_supervision_http.py`
- `MNQ-Pilot/tests/test_supervisor_acceptance.py`
- `MNQ-Pilot/tests/test_supervisor_transport.py`
- `MNQ-Pilot/tests/test_visual_frontend.py`
- `MNQ-Pilot/tests/test_visual_frontend.js`
- `docs/VISUAL-DESK-PHASE3.md`
- `docs/VISUAL-TRADING-DESK-PLAN.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

## Publication

Feature branch: `codex/visual-desk-phase3`. Implementation commit:
`94255db4a4d8eafcb6f2d7423b00f47aa124a976`, published to private `origin` with matching remote SHA and upstream
tracking. All four Windows/macOS Python 3.11/3.12 jobs passed **715 Python +
4 JavaScript tests each**, zero failed/errored/skipped.
[Exact-commit CI](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/37093638401) was checked against job-log test counts, not only badges.
Initial implementation was `375b874`; the final `94255db` correction preserves
differing claims with matching headlines and adds its regression test. Local
verification matches the final counts. This docs-only closeout checkpoint follows
the tested implementation commit; final local/remote synchronization and a clean
working tree are verified after publication. No merge, force push, history rewrite,
secret, runtime database, recording, generated report or backup publication occurred.
Phase 3 is complete within the approved offline infrastructure scope. Model/news
activation and semantic-quality validation remain explicit integration gates.
Stop before Phase 4; phases 4-6 still require approval.

# Offline confluence and neural research

## Shared causal receipt policy v2 - October 8, 2026

New datasets and frozen models bind
`first-trade-receipt-per-minute-contiguous-epoch-v2`. Dataset construction and
shadow both call `ReceiptSampler` immediately after each applied receipt. The
first trade receipt of each event-time minute is selected once; a rejected first
receipt cannot be replaced by a later trade or poll. A compact sample hash binds
its exact feature values, availability, identity and observed coverage. Poll
cadence cannot change that selected prefix. A two-second event-to-availability
bound and same-session availability apply to both producers.

Observed trade silence over ten seconds vetoes subsequent samples for the
entire epoch, even after trading resumes. This matches the conservative shadow
coverage requirement; it does not prove exchange data loss or full-session
coverage. New datasets retain rejected receipt IDs, reasons, times and sample
hashes in source metadata, alongside censoring counts. Original receipts remain
the source of detailed reconstruction. Accepted plus rejected metadata and
encoded bytes have explicit bounds. Earlier datasets, reports, holdout records
and frozen models remain unchanged. Their absent policy binding is legacy /
unspecified and cannot satisfy v2 shadow inference; they are never silently
upgraded. The prior method descriptions below record the v1 checkpoint.

The shadow reader captures the samples while incrementally processing receipts,
then applies delivery gates at the actual clock after replay and before each
score. Catch-up samples older than two seconds are retained as blocked; they do
not become fresh by being read now. Invalid, partial, future or archived source
frames cannot score. Each read freezes its initial byte high-water mark, so
concurrent appends wait for the next poll and cannot falsely mark an entirely
read prefix incomplete. Handoff is bounded at 2,048 samples and shadow evidence
at 16 MiB; overflow fails visibly without evicting prior evidence. Existing
source integrity and final-hash validation remain in effect.

This closes the software first-receipt/first-poll and observed-gap policy
mismatch for valid single-epoch prefixes. It does not establish fresh forward
performance: shadow additionally requires actual delivery freshness, every
selected model feature ready, matching contract and a session strictly later
than evaluation. Offline research may train with explicitly missing features;
shadow retains its stricter required-feature gate. Explicit offline boundary
recovery remains a dataset behavior; the live reader fails closed on malformed
or unsupported receipts and does not silently restart an epoch. Active-source
prefix hashes attest consumed bytes; final manifests establish complete-file
integrity only after finalization. No order, strategy or risk behavior changed.

Synthetic tests exercise fast versus delayed polling with identical sample
hashes/features, dataset/shadow hash matching, permanent post-gap rejection,
late-first-receipt exclusion, stale delivery including slow replay, archive /
invalid / incomplete vetoes, overflow, legacy policy rejection, metadata-policy
mismatch, concurrent append and future/partial-prefix handling.

New offline campaign `campaign-20261008T191302Z-17ce8ff9` preserves the earlier
Practice archive unchanged: 35,662 receipts, 54 labeled observations, zero
policy rejections and one censored ending from one session. Its v2 dataset hash
is `dff21ffd199d89f5cf46e4bfd3b406f05c4f7db5bf782fbf88dce8929250cee9`.
Result remains insufficient data (1/15 sessions); no model or holdout consumed.


## Historical v1 checkpoint: frozen shadow integration - October 8, 2026

The campaign workflow is documented in [CONFLUENCE-PIPELINE.md](CONFLUENCE-PIPELINE.md).
Selected artifacts now retain feature version, input contract identities and
evaluation sessions. Frozen-shadow observation validates the entire wrapper even
when the market frame is unavailable, requires matching feature/contract identity
and rejects sessions not later than evaluation. Generic research datasets without
this binding remain research-only. The runner reads bounded model bytes once,
copies those exact bytes, and seals observations with a final hash/count. The desk
can distinguish current, stale, invalid and archived shadow evidence.

The dataset's first receipt per minute differs from shadow's first available
poll per minute. Dataset labels crossing more than ten seconds of observed
silence are censored, while later observed-prefix rows may remain exploratory;
shadow blocks noncontiguous coverage. Silence does not prove exchange data loss.
This checkpoint does not change that research method or claim sampling/readiness
parity. A shared versioned policy and fresh forward evaluation remain prerequisites
for any activation. No selected model exists for the current one-session archive.

This is an isolated research challenger, not a new trading strategy. It neither
imports broker transport nor changes existing strategies, account limits, Practice
arming or execution. A scored direction is an observation, never an order.

## Dataset and timing contract

The UTF-8 JSONL input starts with schema-version 1 metadata containing
`record_type: metadata`, `dataset_sha256`, `source_status` (`verified`, `empirical`
or `exploratory`) and a `source` object. The digest covers ordered canonical
observation JSON plus LF for each row, using sorted keys, compact separators and
ASCII escaping. Metadata is excluded; the run also hashes the complete file.

Every observation contains `record_type: observation`, `contract_id`,
`connection_id`, timezone-aware `timestamp`, `available_at`, `label_end`, a
`features` map of finite numbers or null, finite signed forward-point `target`,
and nonempty `provenance`. Availability cannot precede the event, and label end
must follow availability within the same Chicago futures trading day. Input is
ordered by availability/event time. Duplicate observation identities, mixed
contracts within a session, duplicate JSON members, invalid hashes and nonfinite
values fail visibly.

The dataset producer must attest that features were known at `available_at` and
the target starts at that decision time or later. The reader cannot establish
these facts from arbitrary supplied numbers. Quote latency, executable fills,
queue position and bracket paths are not reconstructed. Receipt timing and
source continuity belong in the preserved provenance. Unknown options gamma and
unavailable depth remain null; they are never synthesized from candle volume.

## Frozen research method

Sessions use the shared `domain.trading_day` definition. One fixed chronological
60/20/20 split provides training, validation and final evaluation. Earlier labels
must end strictly before the next partition's first availability. Defaults need
15 distinct sessions, at least two rows per partition and both target directions
in training. These are input-support guards, not statistical adequacy claims.

Training fits means/scales on observed training values only. Missing inputs use
the training mean plus a separate missing indicator. All-null training features
are excluded and recorded. A seeded, full-batch, small tanh MLP jointly estimates
signed point change and up-direction probability. A ridge-linear multi-output
baseline shares the same training-only representation. Probability outputs are
uncalibrated research scores. Threshold variants share identical fitted weights.

Bounded trials vary feature subsets, hidden width, learning rate, epochs,
regularization and directional threshold. Neural and linear choices are selected
only on validation net directional markout with deterministic tie breaks and a
minimum observation-support guard. Final comparison also includes abstaining.
The search allows at most 10,000 trials, 500,000 observations, 128 features and
100 million estimated training operations. Budget exclusions and fit failures
remain in the append-only trial ledger. These are deterministic resource bounds,
not a measured wall-clock promise.

Markout equals signed future points times the observed direction times the
shared $2/MNQ point value, less explicit commission and slippage on both sides.
The defaults are $0.75 commission and $0.50 slippage per side per MNQ; the CLI
requires explicit costs. These values are declared assumptions, not a provider
fee claim. Overlapping observations are dependent and their summed markouts are
not an account equity curve. Fill prices, sizing, drawdown, MAE/MFE, R multiples,
native brackets and account rules cannot be inferred from endpoint targets.

This is a single-split exploratory screen. It does not replace M6 rolling
walk-forward evaluation, independent fresh forward shadow evidence, a realistic
account simulation or an explicit promotion review. Prior inspection and repeated
search can invalidate independence even when the local guard permits a run.

## Immutable artifacts and holdout preservation

`run_research(input_path, output_dir, *, max_trials=500, seed=1729,
minimum_sessions=15, commission_per_side_usd=0.75,
slippage_per_side_usd=0.50, holdout_registry_dir=None)` requires a new output
directory. It writes the source-hashed plan, all attempted trials, frozen neural
model and baseline, and final report. Failures retain `FAILED.json`; insufficient
data produces an honest report without consuming final evaluation.

Before calculating final metrics, exclusive creation reserves the exact dataset
hash in `MNQ-Pilot/data/confluence-holdouts/`. Writes are flushed and synchronized;
a partial claim after a crash remains reserved. Concurrent or later reuse returns
`holdout_already_consumed` without repeat final metrics. Preserve this registry
with research evidence. The optional registry path is for isolated workspaces and
tests, not for bypassing consumed holdouts. Changing data or registries can defeat
the local guard; the tool cannot police external copies or prior manual exposure.

`load_dataset` returns metadata, typed records and sorted feature names.
`shadow_score(model, features, threshold=None)` accepts either the raw fitted model
or the full frozen `model.json` artifact. The artifact's selected threshold is
the default; a raw model defaults to 0.55. Model content hashes, dimensions and
numeric types are validated. Every observation explicitly denies execution and
promotion eligibility. Hashes establish integrity, not trusted provenance or
authorization.

From `MNQ-Pilot/`:

```text
python -B -m pilot.confluence_research --input data/confluence.jsonl --output reports/confluence-run-001 --max-trials 500 --commission-per-side-usd 0.75 --slippage-per-side-usd 0.50
```

## Verification

Thirteen focused synthetic offline tests pass on Windows: seeded determinism,
missing features, model tampering and malformed numeric payloads, strict input
identity/timing, chronological purge, train-only scaling, unchanged selection
after heldout-only mutation, retained failures and resource exclusions, immutable
outputs, insufficient data, and concurrent holdout reservation. The temporary
test directory was redirected inside the ignored local backup directory because
the sandbox's default temporary path denied writes. No authenticated provider or
real predictive-performance claim follows from these tests.

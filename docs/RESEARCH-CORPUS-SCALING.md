# Bounded research corpus scaling

October 9, 2026 HST. Branch `codex/orderflow-neural-workspace`, parent `ef6bbff`.

## Change and rationale

The existing builder already streams each raw recording into compact causal
observations. Its combined raw-byte check incorrectly reused the derived dataset
limit: two half-hour recordings occupied 446 MB of a 512 MiB corpus allowance.
The fix separates resource domains without adding another feature calculation,
trusted cache, source rewriting or shard import format.

| Resource | Bound |
| --- | ---: |
| Combined raw corpus | 8 GiB |
| Individual receipt file | 512 MiB, unchanged |
| Explicit sources | 100, unchanged |
| Receipts per audited source | 2,000,000, unchanged |
| Derived encoded dataset including metadata | 512 MiB, unchanged |
| Accepted plus rejected observations | 500,000, unchanged |

The raw limit accommodates 15 individually bounded 512 MiB sources (7.5 GiB).
More than one source per session still counts as one session. Inputs above any
bound fail; there is no truncation, fallback, automatic source selection or
quiet limit expansion. Each raw file is processed incrementally. Derived Python
objects remain in memory with additional interpreter overhead; these limits are
not a measured peak-RAM guarantee. An 8 GiB wall-clock/load benchmark is not claimed.

Extraction now receives the remaining accepted/rejected row budget and retained
encoded byte budget, and checks each completed example/rejection before appending.
Source metadata and final metadata overhead are additionally checked. This closes
the earlier possibility of accumulating another full source's derived evidence
before applying a combined limit. Campaign plans record all resource limits.

Original receipt hashes, source identity, duplicate/overlap checks, local depth
integrity, chronology, immutable outputs and before/after source revalidation are
unchanged. The 15-session requirement, labels, costs, train/validation/holdout
split, missing-feature policy and promotion gates are unchanged. Identical
observations retain their original dataset hash and holdout identity. No broker
connections, order actions or strategy/risk changes are part of this work.

## Verification scope

Seven additional synthetic tests cover raw input larger than a scaled derived
budget with byte-identical output, 15-source chronological sorting and 9/3/3
session partitions, preflight corpus rejection, per-source limits, incremental
row/rejection and byte budgets, immutable output protection, and a corrupt late
source preventing research. Tests use small fixtures with scaled limits, not
synthetic market evidence added to the real corpus.

Files changed: `MNQ-Pilot/pilot/confluence_dataset.py`,
`MNQ-Pilot/pilot/confluence_pipeline.py`,
`MNQ-Pilot/tests/test_confluence_pipeline.py`,
`MNQ-Pilot/tests/test_confluence_scaling.py`, this report, pipeline/validation
documentation, architecture, roadmap and handoff.

Full Windows suite: **1,071 passed / 0 failed / 0 errored / 0 skipped**.
Focused confluence suite: 56 passed. Frontend unchanged; previous 74 JavaScript
passes remain applicable.
macOS remains untested; GitHub Actions remain manual-only.

Real campaign `campaign-20261010T002311Z-b509273d` audited both preserved captures
(800,871 receipts / 111,711 received trade volume) and reproduced **57 labels /
2 eligible sessions / 13 further sessions required**. Its full 93,601-byte dataset
is byte-identical to `campaign-20261009T035503Z-520b3071`, not just equal in row count.
Dataset SHA-256 remains
`e01ba5a43e1b3f5704b8bcc1ea628b95b79dd967ec4d9ff1587753288d096c42`.
Source audit and research report digests also match. No model fit, holdout
consumption or fresh forward observation was manufactured by this replay.

Capacity prerequisite: complete within documented bounds. Research/forward
acceptance: pending at least 13 more eligible distinct sessions, followed by
unchanged chronological evaluation, a frozen model and later fresh shadow data.
Replay performance scales with raw receipt count; reusable cached extraction is
not implemented or assumed. Live promotion and Practice arming remain separate.

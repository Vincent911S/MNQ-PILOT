# Multi-session confluence research and forward validation

October 8, 2026 HST. Parent checkpoint `15473ad`, branch
`codex/orderflow-neural-workspace`. User authorizes continuing research and
forward validation. This does not arm accounts or promote a model.

## Available evidence and frozen procedure

The market-only inventory contains two finalized captures:

| Capture | Futures session | Raw bytes | Depth evidence |
| --- | --- | ---: | --- |
| `orderflow-20261008T191242Z-78a5f395` | 2026-10-08 | 319,257,002 | Original locked-book fault retained; no group metadata |
| `orderflow-20261009T031646Z-542aca2c` | 2026-10-09 | 126,998,583 | Final empirical depth ready; 18,564 complete groups |

The combined campaign selects these exact sources. Both original files remain
immutable. Invalid depth is unavailable, not synthesized or repaired in the old
recording. Practice account history and old paper outcomes are not silently pooled
with this market-only cohort. No selected confluence model artifact exists in the
current research output, so model forward validation cannot begin yet.

The existing method is unchanged: first causal trade receipt per minute,
60-second subsequent-trade markout labels, permanent post-silence epoch exclusion,
explicit missing features, 15 distinct labeled futures sessions, chronological
60/20/20 train/validation/holdout split with label-window purging, seed 1729 and
at most 500 trials. Costs are the declared research assumptions of $0.75 commission
and $0.50 slippage per side per MNQ. Preserve the holdout registry and every failed
trial. The method remains an exploratory single-split screen, not account P&L,
rolling walk-forward certification or a profitability claim.

## Completion gates

1. Collect/audit additional distinct futures sessions with the existing bounded
   market-only collector. Credentials stay local. Prefer comparable declared
   windows; retain unfavorable, incomplete and failed captures. Multiple captures
   in one session do not add distinct sessions. Thirty-minute segments do not
   establish full-session coverage.
2. Rebuild the explicit combined research cohort once sufficient eligible evidence
   exists. Verify source hashes, rejected/censored labels, feature availability,
   contract identity and chronological partitions before fitting. Fifteen sessions
   are only the existing minimum support guard; other eligibility checks can fail.
3. Freeze the selected artifact and its hashes before fresh shadow observations.
   Use an exact new market run in a session strictly later than evaluation. Keep
   scores, abstentions, missing-feature reasons and actual delivery freshness.
   Replaying today's archive after fitting is not forward evidence.
4. Reconcile fresh causal sample hashes against later offline replay of those exact
   receipts. Compare feature values/readiness and timestamps without treating old
   delivery as live. Preserve both matching and blocked observations. Report
   eligible/blocked counts and reasons; do not silently discard unavailable depth.
5. Review fresh performance, sample support, costs, regime coverage and repeated
   walk-forward evidence. The five-minute shadow launcher is an operational smoke
   check, not sufficient trading validation. No automatic success threshold,
   production promotion or broker activation is inferred from a positive score.

Historical candles cannot supply missing historical trade/depth events for this
feature cohort. Imported historical order-flow would need the same identity,
timing and provenance checks; no paid data source is activated by this request.

## Corpus capacity prerequisite

The current raw-input campaign guard is 512 MiB. These two sources total
446,255,585 bytes and fit, leaving 90,615,327 bytes. Further comparable captures
may exceed the guard before 15 sessions exist. Do not delete depth, truncate
recordings or split one session into fake sessions to fit it. A separately tested
bounded, per-source audited dataset/shard aggregation path is needed before a
larger corpus can be evaluated. Preserve byte/row/memory limits, source hashes,
duplicate/overlap checks, feature versions and cross-source temporal ordering.
This limitation is recorded, not bypassed by raising limits during research.

No authenticated collection, broker action, model fitting or promotion is implied
by saving this protocol.

## Verification

All 49 focused confluence model/research/observation/campaign/shadow/status tests
passed, zero failures/errors/skips. No implementation changes were needed for
the current two-source campaign; prior full-suite results remain 1,064 Python and
74 JavaScript passing. macOS untested. Actions remain manual-only.

Combined full source audit: 2 accepted / 0 excluded / 0 invalid, no blockers.
All 800,871 receipts pass and all 111,711 received trade-volume units are conserved.
Original bytes remain bound to their final hashes. Audit acceptance is separate
from depth readiness, statistical adequacy, model acceptance and order execution.

## Completed combined campaign

`campaign-20261009T035503Z-520b3071` finished as `insufficient_data` with
**57 completed labels / 2 eligible sessions / 13 additional sessions required**.
The original capture contributes 30 labels and the fresh capture 27. Two ending
samples, one entry-latency sample and two label-latency samples are censored;
their evidence is retained. No fit, selection or holdout consumption occurred.
Feature version: `orderflow-workspace-v2-depth-integrity`.
Dataset SHA-256: `e01ba5a43e1b3f5704b8bcc1ea628b95b79dd967ec4d9ff1587753288d096c42`.
The dashboard's existing pipeline projection now reports this actual campaign.

Status: multi-session ingestion/research execution verified; research acceptance
and fresh frozen-model forward validation **blocked on additional market evidence**.
Collecting more of the current session can improve coverage but does not reduce
the 13-session shortfall. Do not start shadow with a synthetic/unselected model
or present archive replay as a successful forward test.

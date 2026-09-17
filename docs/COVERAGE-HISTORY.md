# M1 bounded coverage-driven history retrieval

Approved increment on `codex/coverage-history`, based on `0abd74c933d242a49974efb4150a3739e2705803`.
This implements the roadmap's bounded historical lookback increment. It does not
complete M1's provider/calendar acceptance gates or begin M2.

## Acquisition policy

`pilot/history_plan.py` owns frozen `HistoryLimits`, `FeatureWindow` and
`HistoryPlan` records. Planning uses the existing coverage calendar and selected
VWAP anchor, with UTC boundaries and IANA New York futures-day labels. It requests
current-session VWAP/profile, the previous scheduled session, previous week,
week-to-date and the existing 600-bar indicator input context. Profile windows
serve POC/VAH/VAL together; no feature calculations are duplicated. The 600
scheduled-minute target is a retrieval input requirement, never a readiness test.
Unimplemented overnight/order-book features are not fabricated from candles.

The ordinary 14-calendar-day request is retained for compatibility. Earlier
required windows extend that start, capped at 28 days before the cutoff. The
completed-minute seam adds one minute to that maximum span. A verified long
closure can therefore retrieve the actual previous session instead of assuming
14 days always covers it. An unknown previous session is never skipped to claim
an older one is the required session. Missing intervals are not repaired by
fetching unrelated older bars. There is one bounded acquisition attempt; reconnect
retains its existing explicit retry behavior.

Default engineering budgets (not risk parameters):

| Resource | Limit | Enforcement |
| --- | --- | --- |
| Lookback | 28 days plus seam minute | Clamp request start; report excluded window |
| History requests | 32 logical calls per attempt | Count before delegation, including failures; reserve one for seam |
| Rows | 30,000 | Cached rows plus raw returned rows; also check merged retained rows |
| Cache | 8 MiB per contract file | Bounded read; oversized save leaves old file intact |

Only the selected contract's `History/retrieveBars` endpoint is allowed by the
budget wrapper. Authentication calls are outside this history-request count.
Existing transport timeout, pacing, cancellation, worker ownership, validation,
contract isolation and handoff safeguards remain in place. This is not a new
wall-clock deadline or a global disk quota across every contract. A provider
response is already decoded by the existing transport before its row count is
checked; this is not a streaming HTTP response-size limit. Raw duplicates and
out-of-range returned rows conservatively consume the row budget.

Cache schema remains version 1. Missing cache intervals are skipped only when
the entire interval is verified closed by the coverage calendar. Unknown or
scheduled intervals are requested again. Fragmented caches retain the existing
single-range fallback, now subject to the same request/row limits. Cold requests
may still span closures; this increment does not split every day into sessions.
No absent interval is persisted as proof of a closure. Cache writes still use
flush/fsync and atomic replacement; cancellation preserves the prior file.

## Diagnostics and behavior

Existing `market_data.history_coverage` includes `retrieval_plan` (policy version,
contract, calendar version/hash, boundaries, budgets, per-window counts/reasons)
and `budget_used`. Window coverage is `observed`, `incomplete`, `unverified` or
`no_scheduled_minutes`; it is acquisition evidence, distinct from the existing
typed feature readiness states. Counts use the bounded window beginning at
`counted_from`; the original required start remains visible. Missing, clipped,
future-anchor and out-of-schedule intervals cannot be reported as observed
coverage. Observed scheduled minutes do not prove complete trade delivery.

On request/row budget exhaustion, warmup takes the existing observed-live fallback,
remains disarmed and retains `budget_exhausted` with a stable reason and usage.
It does not partially apply the failed history or overwrite a cache with it.
Oversized cache writes do not invalidate otherwise valid downloaded history.
Other history failures retain the existing fallback behavior.

Readiness remains diagnostic (`controls_trading: false`). Signal formulas, risk
rules, strategy parameters, execution and account authorization are unchanged.
Additional historical context can change calculated values where the old fixed
window was insufficient; identical inputs retain the golden decision and replay
results. Replay code fingerprints now include the planner/cache, preventing old
code bundles from silently claiming exact compatibility with this revision.

## Verification and limits

Windows Python 3.12.10: **297 passed, 0 failed, 0 errored, 0 skipped**, 11.374 s,
using `tools/run_offline_tests.py`. Seventeen added tests/assertion cases cover
normal/extended/clipped plans, DST/weekend boundaries, unknown schedules, future
anchors, invalid schedule observations, actual download pagination, cancellation,
contract/endpoint restrictions, failed-request accounting, combined row budgets,
bounded cache preservation and App fallback evidence. Existing golden fixtures,
startup/reconnect, adaptive and capture/replay parity tests pass unchanged.
An initial synthetic long-closure fixture exceeded the calendar's existing
31-day prior-session search; it was corrected to exercise the intended 28-day
retrieval cap within that search. No assertion was suppressed.

The shipped calendar still marks unverified holidays/expiry and out-of-range
dates unavailable. No new real holiday schedule is claimed. Shortened-session
overrides are supported by the existing calendar but require verified source
data. The existing downloader rejects an entirely empty requested dataset; an
unknown closure can therefore still cause observed-live fallback. No provider
credentials, network market-data calls, runtime SQLite migrations or original
runtime/backup changes were needed. [CI run 35219158386](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35219158386)
tested `9b1cc6121fd38e972b6ec028605f02700b453672`: all four Windows/macOS jobs on
Python 3.11.9 and 3.12.10 passed. Each job log confirms **297 passed, 0 failed,
0 errored, 0 skipped**. Desktop/authenticated flows remain untested. The verification
follow-up edits only this document and the handoff, leaving tested code unchanged.

Files changed: `MNQ-Pilot/pilot/history_plan.py`, `history_cache.py`, `server.py`,
`replay_bundle.py`; `MNQ-Pilot/tests/test_history_plan.py`, `test_history_startup.py`;
this document, `CURRENT_ARCHITECTURE.md`, `MIGRATION_ROADMAP.md` and
`SESSION-HANDOFF.md`.

Next recommended increment: source-verified calendar policy and remaining M1
coverage acceptance cases, with provider evidence collected separately under
explicit authorization. Do not introduce readiness trading gates or start M2
until its concrete scope is approved.

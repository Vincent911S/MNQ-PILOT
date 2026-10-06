# Bounded Practice candidate experiment and operations desk

## Approved v10 extension - October 5, 2026

The subsequent user approval extends the experiment to Band 2.5R short, EMA30
both and Channel10 short, with shared limits and a single entry owner. It also
authorizes historical startup coverage. Earlier single-candidate selection and
run results below remain historical evidence. The new experiment has separate
local approval and provenance; see [PRACTICE-TEAM-WARM-START.md](PRACTICE-TEAM-WARM-START.md).

Implementation authorized October 4, 2026 HST; Astra High selected by the user.
Branch `codex/practice-strategy-desk`, baseline `adb6566`.
**Offline implementation and corrected read-only preview passed; order activation pending.**

First authenticated read-only preview reviewed October 4 at 23:12 HST:
account/market connectivity and final flat exposure verified, but local processing
latency caused 19 freshness resets among 328 prints. Order activation remains
blocked until the corrected preview below and exact order-envelope approval.
Original evidence is preserved.

Corrected user-operated preview on `dd32ad4` completed at October 4 23:30 HST:
286 prints, 19 readbacks, zero coverage resets, median/max local processing delay
0.020342/0.051015 seconds, intact evidence/source hashes and confirmed-flat end.
No orders were attempted. The read-only timing gate passed; the manifest remains
disarmed pending exact approval. A short-side order lifecycle is still unverified.

V2 uses a bounded read-only snapshot worker; the consumer remains the sole state
and mutation owner. Entry gating uses a completed reconciled snapshot <=2 seconds
old, rechecked at HTTP dispatch; no write may overlap a pending/unconsumed batch.
No market freshness, risk, signal or geometry limit is relaxed. Full snapshots
retain their existing ten-second duration ceiling. A worker error/late result
halts, cancellation gates each endpoint, and shutdown joins before clearing
credentials. HTTP mutations can still block for their existing transport timeout;
that separate uncertain-outcome behavior is not weakened by this fix.

UI fixes honor hidden chart placeholders, distinguish warmup from absent market
data and label confirmed-flat archived completion without claiming current
exposure. Updated offline suite: 793 Python / 33 JS passed, zero failures/errors/
skips. Corrected provider timing is verified by the preview above; macOS remains
untested.

## Selection and retained evidence

Latest forward run: `forward-paper-20261005T014900Z-83943f50`. Last saved status
October 4 at 22:17 HST: 320,230 accepted prints, zero rejected inputs, 25 closed
paper trades, no open paper positions. No collector process or FINAL/STOPPED
artifact remained when inspected. Cause of interruption is unknown. All files
are preserved; these are provisional interrupted-run observations, not a
completed forward acceptance or independent holdout.

| Frozen candidate | Forward net / trades | Identified-history net | Higher-slippage history |
| --- | ---: | ---: | ---: |
| EMA30, both `c400f70b8d0b6ec208ae` | $148 / 3 | -$553.50 | -$416.50 |
| Band2.5R, short `cb7c153a766c62a6e1f9` | $95.50 / 3 | $414.50 | $257.50 |
| Channel10, short `5d2e460d5da92f815151` | $91 / 3 | -$252 | -$15 |
| Band2R, short `d88b167f7c26dd6791e6` | $80 / 3 | $448 | $234.50 |

Select band2.5R for **execution experimentation**, with band2R remaining the
paper comparator. Selection uses exposed results and must be evaluated on later
prospective observations. The historical study covered twelve RTH sessions;
this forward run was extended-hours. Do not pool these as equivalent experiments.
All three leading forward candidates filled only short trades; direction and
overlapping signals limit apparent diversification. No profitability/pass claim.

## Exact proposed initial order envelope (not armed)

User amendment October 4: v3 raises only the daily loss stop to $1,000. Older
v1/v2 run records retain their $300 policy; compare policy cohorts separately.
Subsequent v4 approval changes sizing to 5–10 MNQ and maximum planned risk to
$250. Profit around $500 is an objective; the existing 2.5R target remains.
Prior one-contract approvals cannot arm this revised envelope.

- Existing locally pinned dedicated Practice account; MNQZ6 only, active-contract
  and exact simulated/tradeable account/name revalidation before execution.
- Frozen band reversion: 10-bar lookback, 0.25 buffer, 0.5 ATR stop, 2.5R target,
  short-only. Reuse `ForwardMarket` / `observe` / `signal_for`; no retuning.
- Five to ten MNQ, one position/pending entry at a time, at most three entry attempts and
  two losing trades per trading day. Repeated runs retain those account counters.
- $250 maximum planned trade risk including a cost/slippage allowance; $1,000
  daily net-loss stop from trading-day starting balance including marked open
  P&L/costs; $200 reserve above the virtual drawdown floor. This is not an intraday
  peak-to-trough trailing limit. Three attempts and two losses still normally stop
  the experiment before the daily dollar ceiling. The $2,000 overall model is unchanged.
- Size down within 5–10 using the minimum of $250, remaining daily loss budget,
  and remaining overall headroom after the $200 reserve. Per-contract planned
  risk is stop distance times $2 plus $3.72: $1.22 round-trip fees, $2 execution
  allowance and $0.50 for outward tick rounding of an averaged native bracket.
  If fewer than five fit, skip the signal. The original ATR stop is unchanged.
- $1,500 daily profit objective; also size down for planned net-target headroom,
  or skip if five contracts cannot fit. Stop
  before forcing another opportunity. Slippage, gaps and asynchronous operations
  can exceed targets/loss budgets; they are not guaranteed dollar caps.
- Exact signal limit, no price chasing. 15-second entry expiry, native stop and
  target, ten-minute holding ceiling, two-hour run and bounded cleanup observation.
- Broker rejection, uncertain transport, conflicting ownership or failed
  reconciliation halts; no mutation retry or blind cancellation of protection.
  An observed exclusively owned position may be closed once on a market/risk
  fault while keeping its bracket. An uncertain result retains protection and
  the account reservation for operator reconciliation.
- Ctrl+C is a **halt**, not a guaranteed flatten command. Inspect the Practice
  account after an interrupted/uncertain run; never assume the last UI means flat.
- Require exclusive account use and Auto OCO mode. No manual/copy/legacy Practice
  runner in parallel. No Combine, Express Funded or live account orders.

The concrete envelope, prior evidence review, code/config hashes, account baseline
fingerprint and <=24-hour expiry must be approved in the ignored local manifest
before the execution launcher can ask for its exact console confirmation.
General implementation approval is not that local arming step.

### Quantity and provider limitations

A 10-point signal stop with ten contracts has $237.20 planned risk and $487.80
planned net target at 2.5R. A 20-point signal stop with five contracts has $218.60
planned risk and $493.90 planned net target. These illustrate sizing, not new
fixed stops. A four-point signal stop remains four points and caps at ten
contracts: $117.20 planned risk / $187.80 planned net target. Nothing forces
volatility, a $500 target or a daily profit deadline. Native target rounding may
slightly change realized risk/reward; fills, costs and slippage determine results.

Full entry and exit quantities can span multiple fill rows. Each filled order
must match the weighted price, exact quantity, side and trade history. Fees are
pinned per contract; aggregate gross/net results must reconcile the broker
balance. A fractional-tick order/position average is accepted only when its
quantity-weighted total can represent tick-aligned fills. Actual fill and native
order prices remain tick aligned; the legacy smoke validator keeps its defaults.

Every native stop side and target side must cover the complete position. For a
fractional average, the experiment requires outward tick-rounded stop/target
prices; this is an explicit validation assumption, **not provider certification**.
Unexpected protection triggers the existing single controlled close of a fully
owned position. Observed partial entry, partial exit, conflicting readbacks or
unexpected remaining size instead halt without mutation and preserve protection,
evidence and account reservation for operator reconciliation. Partial lifecycle
automation is not implemented. Missing/changed fee semantics also block acceptance.
Sequential REST snapshots can disagree when a fill arrives between endpoint
reads. Parent/exit rows in open orders must agree with historical order state,
and all historical fills must match trade quantities, sides and weighted prices
before any cancel/close permission is granted. Conflicts halt rather than acting
on an older unfilled parent or an older full-position snapshot.

## Account model and source checks

Practice broker balance and the virtual $50K account are distinct. The latter
starts at the first reviewed experiment balance, targets $3,000 and trails a
$2,000 floor on end-of-trading-day balances, capped at the starting balance.
Intraday marked exposure counts toward headroom. A stricter personal 50%
consistency model raises the virtual required profit if best-day net exceeds
half the initial target. Consecutive runs share realized account history;
previews/paper accounts cannot change it. A balance discontinuity, failed journal
integrity or unfinished execution blocks the next order run. No reset CLI exists.

Topstep pages inspected October 4, 2026 HST:

- [Consistency](https://help.topstep.com/en/articles/8284208-consistency-at-topstep):
  currently 55%, with no hidden buffer. The user's $1,500/50% preference remains
  the stricter experiment policy; $1,540 is not encoded as a safe allowance.
- [Maximum Loss Limit](https://help.topstep.com/en/articles/8284204-what-is-the-maximum-loss-limit):
  $2,000 for $50K, EOD trailing and intraday enforcement including unrealized P&L.
- [Fees](https://help.topstep.com/en/articles/8284213-topstepx-commissions-and-fees):
  dated July 28, MNQ $1.22 round trip including $0.50 commission.
- [ProjectX native brackets](https://gateway.docs.projectx.com/docs/api-reference/order/order-place/):
  Auto OCO mode required. Official short example uses positive stop/target
  distances; real short-side protection remains to be observed.

Preserved prior long smoke-test evidence reported $0.36 API fees per side and
a $0.50 gross loss. Adding $0.25 commission per side yields -$1.72, matching the
observed balance change. This supports a **versioned empirical API fee mapping**;
the new runner requires exact reconciliation each round trip and stops if it
changes. It does not silently fit fees to balance or rewrite the old result.

The previous `STALE_OR_CLOSED_MARKET` subtype was not logged. It cannot honestly
be reconstructed. New diagnostics distinguish subscription/connection, bid/ask/
trade event/receipt freshness, crossed/wide quotes and quote/trade disagreement.
The existing two-second quote checks remain intact.

## Architecture and records

`practice_candidate` is a separate local process with one state owner. A bounded
receipt queue from `CandidateFeed` shares the acknowledged quote/trade connection.
Signal generation reuses the existing completed-bar calculations. The one-shot
transport gate reuses the smoke transport's HTTP boundary while supplying a
separate fixed candidate policy. Existing continuation adapter, production
strategy/risk settings, legacy Practice runner and forward collector are unchanged.

Raw normalized trade receipts, processed times, decisions, blocked candidates,
broker readbacks, intent-before-send events and reconciled results are retained
under `MNQ-Pilot/reports/practice-runs/`. Journals are append-only, fsynced and
hash-chained; raw receipts flush at least once per second and are bound by final
hash. A crash may lose its last buffered raw tail and remains incomplete.
Each run gets exclusive plan/FINAL/REVIEW files; snapshots alone are replaceable.
An exclusive account reservation survives uncertainty and is archived only after
durable confirmed-flat completion. Databases/backups are not migrated or modified.

`practice_records` compares runs and retains losing/zero-trade/incomplete outcomes.
`REVIEW.json` records descriptive results, input digests, source/policy cohorts and
review-only proposals after each completed runner invocation. Dashboard review
also includes unfinished evidence. No neural training, automatic parameter
changes, risk increases or production promotion. Twenty sessions/thirty trades
is only an insufficient-evidence support check, never proof of alpha.

Older smoke journals remain in `reports/practice-certification/`; they are not
silently imported as strategy performance or combined with the new account path.

## Dashboard and operation

`View-Practice-Desk.cmd` serves the consolidated workspace at
http://127.0.0.1:18769/. It owns no App, engine, broker client or runtime database.
Only allowlisted static assets and GET projections are served on loopback.
Mutations and foreign Host headers are refused. This is accessed on mobile via
the user's remote PC connection; no public tunnel or LAN exposure was added.

The main view focuses on account, market, position/native protection, marked P&L,
virtual account objectives, candidate ranking, trade/order history and run events.
Research/method detail is collapsed. Mode, stale evidence and faults stay visible.
Missing values/unknown exposure remain unknown. Broker and forward-paper samples
remain distinct. Select an archived Practice run without overwriting its evidence.
The original visual desk and current forward viewer are preserved separately.

1. Prepare a disarmed local manifest once using
   `.venv\Scripts\python.exe -B -m pilot.practice_candidate --prepare`.
2. Close competing Topstep/browser/API sessions. Run `Check-Practice-Candidates.cmd`
   and enter credentials locally. This is a **60-second read-only preview**; it
   cannot place/cancel/modify/close orders, even if a prior manifest was approved.
3. Review its account/contract, market quality, baseline fingerprint, preflight
   activity, preserved prior test and source/config hashes. Do not approve a
   changed baseline or infer history completeness from empty REST rows.
4. After exact envelope approval, record a short-lived local approval and run
   `Test-Practice-Candidates.cmd` with the matching console phrase. No launcher
   should be authenticated or armed automatically by the dashboard/research layer.
5. After any failure, inspect and reconcile the retained run before another
   attempt. Never delete a reservation/journal to bypass an uncertain state.

macOS launchers use the native venv via `bash`; macOS operation remains untested.
Live short entry, native bracket geometry, full signal-to-fill lifecycle and
the new dashboard's authenticated readbacks are **not yet provider-certified**.
The v4 size increase is user-approved; it does not establish that a 2–3-day
Combine attempt is viable. No deadline forces a trade.

## Verification

Offline synthetic tests cover policy/counter/floor constraints, signed short
brackets, source signal dispatch, preview mutation denial, ownership, protection,
expiry, fee reconciliation, uncertain sends, reservations, archive tampering,
unknown/stale UI values, host/mutation denial and readable candidate rankings.
Final suite counts and publication are recorded in SESSION-HANDOFF.md.

Independent execution review identified and closed three issues before activation:
historical working siblings could contradict flat readbacks; changed fees could
reconcile balance while exceeding the fixed fee budget; duplicate launch refusal
could expose an incomplete archive directory. Regression tests now require
terminal order/fill consistency, consecutive flat reads, exact $0.36 API fees
per contract per side, and reservation-before-directory creation. A fresh history read
after reservation/login carries prior daily counters; unknown intervening account
activity blocks a new entry. No authenticated test was used for these checks.

## Files in this phase

- Root `AGENTS.md`; `docs/SESSION-HANDOFF.md`, `CURRENT_ARCHITECTURE.md`,
  `MIGRATION_ROADMAP.md` and this report.
- `MNQ-Pilot/pilot/practice_candidate.py`, `practice_candidate_client.py`,
  `practice_candidate_feed.py`, `practice_policy.py`, `practice_records.py`,
  `practice_desk.py`, `practice_readback.py` (v2).
- `MNQ-Pilot/dist/practice-desk.html`, `practice-desk.css`, `practice-desk.js`.
- `MNQ-Pilot/tests/test_practice_candidate.py`, `test_practice_desk.py`,
  `test_practice_desk.js`, `test_practice_readback.py` (v2).
- `MNQ-Pilot/Check-Practice-Candidates.cmd` / `.command`,
  `Test-Practice-Candidates.cmd` / `.command`, `View-Practice-Desk.cmd` / `.command`.

# M2 order-flow engine and phase acceptance

## September 25 empirical authorization

The user now explicitly authorizes best-supported assumptions rather than
waiting for provider clarification. [The empirical policy](M2-EMPIRICAL-POLICY.md)
records the revised bounded engine scope, evidence limits and recovery rules.
The original provider-verification gate below remains a production-assurance
follow-up; it no longer blocks this empirical observational scope. No M3 or
trading activation is authorized by this change. The report below records the
prior strict-mode checkpoint and its evidence.

## Authorization and scope

The user authorized work through the entire M2 phase on September 23, 2026 HST.
Routine increment approvals are no longer required. Preserve the accepted M1
foundation and all existing strategy/risk/order behavior. Stop at the phase
boundary, or at a genuine external acceptance blocker; do not silently redefine
M2 as complete. Starting checkpoint: `c561f83`; working branch:
`codex/m2-order-flow-engine`. No M3 agent interfaces are part of this work.

## Research and provider contract

The [official ProjectX realtime interface](https://gateway.docs.projectx.com/docs/realtime/)
was reviewed again September 24 UTC. It identifies depth categories, price,
volume/currentVolume and timestamps, and separately defines buy/sell trade
messages. Its example resubscribes after reconnect. The reviewed material does
not define a snapshot-completion marker, exchange sequencing, atomic depth/best
updates or precise zero/delete/reset guarantees. Targeted searches of the
official documentation did not resolve these omissions. The current [official REST
specification](https://api.topstepx.com/swagger/v1/swagger.json) also exposes no
depth/snapshot endpoint that resolves bootstrap. This is a statement
about available evidence, not proof that provider guarantees do not exist.

Local evidence supports absolute level volume, zero removal and a Reset at
each tested startup. Controlled resubscription passes. Best-price notifications
can briefly disagree with the candidate ladder. These facts support a bounded
**observational adapter**, not certification of full exchange-book continuity.
Acknowledgement is not snapshot completion, level count is not completeness,
and local receipt numbering is not exchange sequencing. `GatewayDepth` trade
category 5 is never reinterpreted as a classified aggressor print.

The adapter preserves discrepancies and their counters. It does not sort
provider timestamps, subtract guessed executions, overwrite levels using best
notifications or repair a gap with a lone later update. Unknown capability is
carried into feature availability. Existing synthetic book rules remain intact;
in particular, observed absent-level zeros do not justify changing that model's
strict protocol or declaring the actual provider protocol equivalent.

## Calculation methodology

All prices and calculations use explicit tick units/Decimal where applicable.
For best bid B, best ask A and corresponding quantities Qb/Qa:

- Spread: A-B in points, with the corresponding tick count.
- L1 displayed imbalance: (Qb-Qa)/(Qb+Qa), dimensionless.
- Observed top-N displayed imbalance: the same ratio of summed quantities over
  the explicitly named number of observed levels on each side. It is neither a
  full-book statistic nor event-based order-flow imbalance.
- Weighted midpoint / microprice proxy: (A*Qb+B*Qa)/(Qb+Qa). This is a mechanical
  L1 statistic, not a fitted fair-price forecast. [Stoikov's micro-price research](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2970694)
  distinguishes its estimated micro-price from the weighted midpoint; M2 does
  not claim to implement that fitted model or its empirical performance.
- Trade flow: separately observed buy, sell and unclassified contracts, signed
  classified volume, observed-segment cumulative delta and bounded receipt-time
  event/contract rates. A late-start segment is not a complete session. Unknown
  side is not neutral flow; full delta is unavailable when classification is
  incomplete. Receipt-time rates are not exchange-time rates.

No OHLC-derived aggressor volume or inferred historical order book is allowed.
Existing per-bar Market delta/footprint arithmetic remains unchanged; the new
service does not replace strategy inputs. Invalid, stale or unavailable values
use no numeric value rather than misleading zeroes. Pure calculations and
serialized event application are reusable by live consumers and offline replay.

## Research-only definitions

These are input/label definitions for future research, not enabled signals or
claims of trader intent. No arbitrary fitted thresholds are shipped as strategy.

| Concept | Proposed measured inputs and exclusions |
| --- | --- |
| Absorption candidate | Classified aggressive executed volume within a fixed price band/time window, limited adverse price displacement and observed replenishment on the opposing displayed side. Requires synchronized valid trade/depth coverage; cannot infer hidden liquidity or intent from OHLC or a size disagreement. |
| Exhaustion candidate | Decline in same-direction classified trade rate/volume versus a past-only reference window, with loss of price progress. Missing/stale data cannot count as exhaustion. Define windows/thresholds before chronological validation; do not use future reversal to label a live signal. |
| Pulling/stacking | Negative/positive net displayed-quantity change at fixed price levels within a fixed interval. Exclude startup/reset/gaps and distinguish levels moving out of the observed scope. Without order identifiers and execution attribution, negative change is not certified cancellation and positive change is not proof of new independent orders. |

[Cont, Kukanov and Stoikov](https://arxiv.org/abs/1011.6402) study event-based
order-flow imbalance across multiple order-book event categories. Our snapshot
quantity ratio is deliberately labeled displayed imbalance and does not claim
to reproduce that event-based measure. No research finding is treated as proof
of profitable MNQ trading or as authorization to change signals.

## Provider evidence still required for verified production assurance

Before claiming verified production ProjectX depth bootstrap, request an
authoritative provider answer or a documented protocol reference for:

1. What marks the end of initial depth after SubscribeContractMarketDepth and
   Reset? Does acknowledgement establish ordering with that boundary?
2. For each side event, is volume an absolute level quantity? Is zero an
   idempotent deletion, and what does deletion of an unseen level mean?
3. Are best-price categories generated independently of side-level categories?
   Which fields are authoritative when their quantities temporarily disagree?
4. What depth scope/level limit is guaranteed? How are unseen out-of-range levels
   removed, and what exactly does Reset clear and replay?
5. Is there exchange/provider ordering or gap detection not present in the
   documented payload? What continuity can clients claim after reconnect?

Do not send credentials with these questions. No support message has been sent
on the user's behalf. Repeating a short successful capture cannot supply missing
protocol guarantees. These provider semantics are a roadmap acceptance gate,
not a reason to pause unrelated implementation between routine increments.

## Prior strict-mode verification and phase disposition (September 24)

**M2 NOT YET ACCEPTED: external provider-semantics gate remains open.**
The user authorized finishing the phase, not waiving its existing acceptance
criteria. No new increment approval is needed to resume the remaining M2 work
once that evidence is available. Do not start M3.

| M2 requirement | Disposition |
| --- | --- |
| Contract/epoch-aware immutable depth messages and bounded book | Existing synthetic protocol plus new observational ProjectX candidate adapter; no synthetic rules silently relabeled as provider facts. |
| Reset, disconnect, stale and gap handling | Tested invalidation/clear and explicit recovery ownership; one connection per adapter, new adapter for reconnect. No ready book inferred from resubscription. |
| Spread, displayed imbalance, weighted midpoint proxy | Shared pure implementation with per-feature status, units, reviewed capability gate and provenance. ProjectX capabilities are not promoted automatically. |
| Buy/sell flow, observed-segment cumulative delta and velocity | Shared bounded accumulator consuming existing TradeEvent, with unknown-side handling, session/epoch scope, full-window warmup and stale/gap failure paths. No replacement of Market's existing strategy features. |
| Research definitions | Absorption, exhaustion and pulling/stacking defined above; no unvalidated trading detectors enabled. |
| Synthetic and preserved-data replay evidence | New tests plus replay of the two real depth captures and two real trade-receipt epochs described below. |
| Verified provider bootstrap/mutation/continuity contract | **Open external gate.** Reviewed public docs and captures do not establish the required guarantees. |
| Live production adapter/service integration and acceptance | **Not enabled/accepted.** Depends on the preceding gate; neither an unavailable output nor passing synthetic tests is a waiver. |

### Implemented interfaces and ownership

- `pilot/projectx_depth.py`: pure, single-writer candidate adapter; no transport,
  account or order access. Preserves mismatch counters and never reports ready.
  Reconnect uses a new instance. Same-connection explicit epochs retain receipt
  and time highwaters; epoch history is bounded, not an unbounded identity map.
- `pilot/order_flow.py`: shared immutable per-feature values and pure book
  calculations; bounded trade-flow state with explicit configuration/version and
  local-only continuity labeling. Unknown full delta is None; classified-only
  delta is a distinct feature. Rates use (now-window, now], receipt time and a
  full observed-window warmup, with units and fixed configuration retained.
- `pilot/depth_capture_replay.py`: bounded read-only capture validation and replay
  through the adapter and shared calculations. Hash-checks the consumed bytes
  against the strict analyzer result, rejecting file changes between reads.
  It leaves intentionally interrupted captures rejected as normal completed
  inputs rather than rewriting their evidence. No authentication or file writes.
- The two previous capture diagnostic modules, production TradeStream, server,
  Market, strategy, risk, order code and database schema are unchanged.

### Preserved-data evidence

The original 8,987-observation capture reproduced exactly: 1 best-price and
2 quantity discrepancies, 284 absent-level zero updates, 100/100 ending candidate
levels, zero malformed inputs or local sequence gaps. The recovered 7,755-event
capture reproduced 0 best-price and 2 quantity discrepancies, 181 absent-level
zeros, 99/100 ending candidate levels. All five ProjectX book-derived feature
outputs remain unavailable/None, as intended; neither capture falsely becomes
ready. Their original hashes remain unchanged:

- `88fa8f3a3004d4ab31c08a1b05b0624bac3fc7ce773fddad1334f5136c2dc317`
- `a111e80261dddcf5d380083ca1c209ad12434289f22c3bc66cd1057ed650218f`

The preserved M1 bundle was read-only, with unchanged file SHA-256
`5ceef2468c58180e4ebbfb642948b8e2b88c0472af7ba541ed9b8d3a89f47444`.
Its 319 first-connection receipts produced buy=165, sell=211, unknown=0 and
observed-segment delta=-46; the 503 recovery receipts produced buy=319, sell=292,
unknown=0 and delta=27. The accumulator was new per connection. These are
receipt-segment statistics, not whole-session delta or 822 strategy-applied
prints. Historical candles were not converted into flow. Existing M1 applied
replay parity remains a separate result, not recertified by these statistics.

### Files changed

`AGENTS.md`; `MNQ-Pilot/pilot/order_flow.py`;
`MNQ-Pilot/pilot/projectx_depth.py`; `MNQ-Pilot/pilot/depth_capture_replay.py`;
`MNQ-Pilot/tests/test_order_flow.py`; `MNQ-Pilot/tests/test_projectx_depth.py`;
`MNQ-Pilot/tests/test_depth_capture_replay.py`; this report;
`docs/SESSION-HANDOFF.md`; `docs/CURRENT_ARCHITECTURE.md`;
`docs/MIGRATION_ROADMAP.md`.

Final local verification: **449 passed / 0 failed / 0 errored / 0 skipped**,
Windows Python 3.12.10, full offline network-guarded suite, 11.028 seconds.
This adds 36 tests: 20 provider-adapter, 11 order-flow and 5 capture-replay.
Exact implementation commit: `097138019ecb2d1f643df90691a98e8c80b9d17b`.
[CI run 35942812599](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35942812599)
passed all four Windows/macOS Python 3.11/3.12 jobs, each **449 passed / 0 failed /
0 errored / 0 skipped**. The evidence-only documentation commit follows this
implementation. Branch `codex/m2-order-flow-engine` is pushed to private origin;
no merges, force pushes or runtime-data publication.
The new modules do not import into existing production paths. A complete green
suite is necessary evidence, not proof of the missing provider guarantees.
No authenticated session was started in this work. Authenticated macOS remains
untested. No runtime recordings, databases, backups or credentials are committed.

September 24 HST follow-up: [provider clarification packet and acceptance plan](M2-PROVIDER-QUESTIONS.md)
is prepared, not sent. Public research has not closed the external gate.

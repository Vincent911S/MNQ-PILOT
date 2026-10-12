# TradingAgents assessment - October 11, 2026 HST

Status: initial assessment below; user subsequently approved implementation.
The local research-only adaptation is documented in [supervisor implementation](TRADINGAGENTS-SUPERVISOR.md).
The full upstream package is not installed and has no broker authority.

TradingAgents is the closest of the reviewed projects to the user's desired
research-firm organization. It complements MNQ PILOT rather than replacing the
market-data, deterministic decision, risk and execution layers. Its specialist
reports, bull/bear debate and manager workflow are useful architecture patterns.
The repository supports selectable analyst roles and model tiers; running every
role on every market event would be expensive and unsuitable for our fast path.
[Repository](https://github.com/TauricResearch/TradingAgents).

The graph operates around instrument/date analysis and persistent reports. MNQ
would need exact contract, receipt-time market context, futures sessions and
availability-aware external evidence. Company fundamentals should become
Nasdaq constituent/breadth and macro context; an equity-style report alone does
not supply microstructure evidence. This is our integration assessment, not an
upstream guarantee. [Inspected graph](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/graph/trading_graph.py).

The inspected reflection mechanism asks an LLM to summarize settled decisions
into textual lessons used in later prompts. That is useful memory, but does not
train network weights or demonstrate that later decisions improve. We would
preserve immutable decisions, outcome availability and model/prompt versions,
and test memory-on versus memory-off chronologically before claiming a benefit.
[Reflection source](https://github.com/TauricResearch/TradingAgents/blob/main/tradingagents/memory/reflection.py).

## Proposed fit, reusing existing MNQ boundaries

| Component | Proposed responsibility |
|---|---|
| Existing market/order-flow services | Verified observations and explicit unavailable fields |
| Kronos challenger | Frozen forecast evidence and measured baseline comparisons |
| News/macro analyst | Dated sources, event context, Nasdaq sector/constituent impact |
| Bull and bear researchers | Competing hypotheses, contradictions and invalidation conditions |
| Existing supervisor extended with a research manager | Reconcile evidence into a typed, expiring research proposal |
| Nautilus offline adapter | Independently test a frozen proposed policy under declared fill/cost assumptions |
| Existing risk/execution | Sole deterministic account/permission authority; unchanged |
| skfolio, later | Allocation research once several independently validated return streams exist |

The UI can show actual report production, source links, disagreements, elapsed
time and outcomes through the existing activity records. An animated agent must
not imply real work occurred when it did not. Missing inputs and low confidence
should produce a no-proposal result rather than an invented bullish percentage.

Start with bounded slow updates on meaningful context changes, cached observations,
one debate round, a per-cycle token/cost cap, and a timeout. Exact budgets and
provider/local model are still to be selected. External text is untrusted data:
no shell, credentials, configuration mutation, orders or risk-limit tools should
be available to research agents. Structured output needs deterministic validation.

For credible improvement, record a hypothesis before outcomes, score later unseen
sessions after costs, compare the manager against the same inputs without debate,
and retain failed proposals. Add out-of-sample challenger training separately from
LLM reflection. Neither conversation quality nor agreement establishes alpha.
No autonomous risk escalation or live promotion is proposed.

The reviewed current LICENSE is Apache-2.0; pin a reviewed revision and retain
its required notices if code is incorporated. No TradingAgents dependency or
source was installed in this change. [License](https://github.com/TauricResearch/TradingAgents/blob/main/LICENSE).

Recommendation: use these patterns for the slow research supervisor after the
approved Kronos/Nautilus foundation, with an explicit implementation scope.
They are the best fit for the agent-team experience; Kronos and Nautilus remain
important for quantitative predictions and independently measured simulation.

# ProjectX depth feasibility review

Reviewed 2026-09-18. Branch `codex/projectx-depth-review`, based on `15c49e8`.
Documentation and local read-only inspection only; no depth subscription or
broker order was attempted. M1 remains CONDITIONALLY COMPLETE / LIVE VALIDATION
PENDING. Do not build more synthetic metrics as a substitute for provider facts.

## Confirmed public interface, not confirmed account access

[ProjectX realtime documentation](https://gateway.docs.projectx.com/docs/realtime/)
documents `SubscribeContractMarketDepth` and `GatewayDepth` on the market hub.
The callback includes contract identity. Depth fields include timestamp, type,
price, volume and currentVolume. Its enum includes side, best-price, reset and
other event categories. The reconnect example resubscribes.

The reviewed page does not specify a snapshot-complete boundary, deletion rule,
sequence identifier, quantity mutation algorithm, atomic batch boundary or exact
reset scope. Those omissions block a reliable mapping to our book model.
These are limits of the reviewed documentation, not proof those facilities do
not exist. In particular, do not choose volume vs currentVolume by intuition.

[Topstep's data guide](https://help.topstep.com/en/articles/8284120-level-1-and-level-2-market-data)
distinguishes included Level 1 from the separately purchased Level 2 bundle.
[API access](https://help.topstep.com/en/articles/11187768-topstepx-api-access)
has its own subscription/linking process. Neither general API access nor a
previous successful trade subscription establishes this user's depth entitlement.
The user reports having API access only, without Topstep Level 2, and obtaining
CME data through Bookmap data instead. This is user-reported entitlement status,
not an authenticated account query. No add-on was purchased by this task.

The public [REST specification](https://api.topstepx.com/swagger/v1/swagger.json)
was also reviewed; it does not establish a depth-bootstrap or depth-entitlement
query contract. Availability of historical OHLC is not historical depth access.

## Compatibility decision

| Synthetic rule | Provider evidence needed before mapping |
| --- | --- |
| Explicit bounded snapshot | How initial levels arrive, how completion is marked, and level limit |
| SET absolute quantity | Which quantity field is authoritative, and whether updates are absolute or relative |
| DELETE existing price | Exact deletion event/value; meaning of an unseen-price deletion in partial depth |
| Strict per-event sequence | Actual sequence scope or an honest unverified-continuity policy; never relabel a local counter |
| Noncrossed atomic mutations | Whether multi-level changes arrive atomically or may transiently cross |
| Explicit reset/new epoch | What reset clears, whether replay/bootstrap follows, and how missed intervals are handled |

The synthetic model remains isolated. It is a reference for explicit assumptions,
not an adapter specification. No capability evidence is promoted to verified.
Best prices alone cannot establish sizes, microprice or a depth ladder.

## Local check and next evidence

At inspection the local dashboard was offline and disarmed, without position,
pending order or selected contract. The tool process has neither username nor
API key in its environment. Credentials in another application process are not
extracted or exposed. The dashboard has no depth-subscription diagnostic route.
Market closure further prevents a meaningful active-depth comparison.

1. Topstep Level 2 is absent according to the user. Do not require purchasing
   another subscription before assessing the existing Bookmap source below.
2. Obtain provider clarification of every unresolved mapping above. Questions
   can be sent by the user through their existing ProjectX support channel;
   this task has not contacted anyone on the user's behalf.
3. After confirmation, build a narrowly scoped read-only capture probe, separate
   from the strategy app. It may authenticate and subscribe to market data only;
   never touch order endpoints, account positions, journals or live risk settings.
4. During an active session, capture bounded sanitized market payloads and
   acknowledgement/reset evidence locally; compare multiple levels to the user's
   DOM and observe a controlled reconnect confined to the probe socket.
   No global network interruption or copied application credentials.
5. Success means entitlement plus understood bootstrap/mutation/reset semantics,
   not merely a successful subscription. No events while closed is inconclusive.
   Unknown sequencing remains explicitly unknown even if a short capture looks
   consistent. If semantics cannot be established, do not activate a depth book.

The probe is the next proposed implementation, not delivered by this review.
M1 live-validation and provider-semantics gates still apply to integration.

## Existing Bookmap source: preferred next feasibility check

The user clarified that Bookmap Global is the platform subscription and
BookmapData CME is a separate raw market-data feed subscription. These must be
tracked separately; platform access is not the data subscription. The exact
installed connection, instrument capabilities and version have not been inspected.
Do not infer dxFeed/Rithmic credentials or MNQ entitlement from that statement.

The official [Bookmap Python API](https://github.com/BookmapAPI/python-api)
supports add-ons attached to a running Bookmap instance, with depth subscriptions
and instrument capability metadata. This is evidence of an add-on route, not a
standalone BookmapData server endpoint or proof of this user's enabled features.
[Bookmap's L0 examples](https://github.com/BookmapAPI/Layer0ApiDemo) import data
into Bookmap; they should not be mistaken for an export API.

Recommended next step: inspect the user's installed Bookmap connection/version
and API availability, then define a read-only local add-on feasibility probe.
First establish actual instrument identity, price/size units, event timestamps,
depth/MBO capability, snapshot completion and reset semantics. MNQ and NQ books
must not be substituted for each other. Keep provider-specific raw observations
separate; never relabel Bookmap data as ProjectX or synthetic.

External use of the subscription is not established by API existence. Ask
Bookmap to confirm the supported personal local analysis/bridge arrangement for
the user's exact feed/plan before implementing external extraction; the
[subscriber agreement](https://bookmap.com/agreements/Bookmap_Data_Subscriber_Services_Agreement.pdf)
contains data-use restrictions. No agreement was accepted or support message
sent by this task. This review does not conclude the proposed use is prohibited
or that another purchase is necessary.

Decision: defer the ProjectX depth adapter; assess the existing Bookmap route
first. No Bookmap software, settings, add-on or data export was changed here.

## Verification

Exact prior code `15c49e8` passed
[CI run 35411986251](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35411986251):
Windows/macOS Python 3.11.9 and 3.12.10, each **362 passed, 0 failed, 0 errored,
0 skipped**. No tests rerun for this documentation-only review. No application,
strategy/risk/order logic, runtime database or recording changed.

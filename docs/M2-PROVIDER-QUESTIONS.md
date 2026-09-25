# M2 provider clarification and acceptance plan

September 25 update: the user authorized proceeding under an explicit
[empirical policy](M2-EMPIRICAL-POLICY.md). This packet is optional follow-up for
production assurance, not a blocker for the bounded M2 observational engine.
It remains unsent; no provider answer or guarantee is implied.

Prepared September 24, 2026 HST. Status: **draft, not sent; provider response pending**.
Related implementation: `0971380`; checkpoint before this research: `ebf3ba8`.
No new authenticated session, credentials, orders or runtime database changes.

## Where to ask

[Topstep's API help article](https://help.topstep.com/en/articles/11187768-topstepx-api-access)
directs community technical questions to `#api-trading` in its linked official
Discord. It does not offer coding/implementation support; the listed billing
address is for subscription/account-linking issues, not a promised protocol
engineering contact. The [ProjectX dashboard](https://dashboard.projectx.com/)
also describes centralized API support. Ask for a provider-authored protocol
reference or escalation to someone who can confirm the wire semantics. Community
replies can be leads, but are not automatically provider guarantees.

## Copyable question packet

Subject: GatewayDepth bootstrap, volume and reconnect semantics for MNQ

I have active TopstepX API and Level 2 access. I am implementing a read-only
MNQ depth consumer using SubscribeContractMarketDepth / GatewayDepth. Subscription
and a controlled disconnect/resubscribe work. Could you point me to the protocol
specification or confirm the following for the current TopstepX feed?

1. After subscription or type 6 Reset, what marks completion of the initial
   depth image? Does the invocation acknowledgement occur before or after that
   image? We receive startup records with year-0001 timestamps. Is there a
   documented completion marker or other supported bootstrap procedure?
2. For type 1 Ask and type 2 Bid, is volume the absolute displayed quantity at
   that price? Does volume=0 remove that price idempotently? What does an
   unseen-price zero mean, and what is currentVolume used for in these types?
3. Are type 9 NewBestBid / type 10 NewBestAsk generated independently of side
   updates? Should those notifications mutate a local ladder or only describe
   best-price information? We observe brief quantity disagreements. For example,
   at 2026-09-24 00:55:06.580819 UTC on MNQZ6, a best-bid notification reports
   quantity 2 at 30707.25 while the preceding side updates leave quantity 3.
   The next same-side best notification agrees again. Which fields should a
   consumer treat as authoritative, and are messages/batches atomic?
4. What depth scope or level limit is provided? How are levels removed when
   they leave that scope? What state does Reset clear, and does it always
   precede a fresh image on subscription/reconnection?
5. Is there a provider sequence, gap indicator or resynchronization endpoint
   beyond timestamp/type/price/volume/currentVolume? If not, what bounded
   continuity/freshness claims are supported within a connection? We already
   discard state and resubscribe after disconnect; we do not assume continuity
   across the outage.

I am asking for supported feed semantics, not help coding a strategy or a
guarantee of perfect delivery. No credentials or account identifiers are included.
An explicit statement that a guarantee is unavailable is also useful.

## Additional research result

The [official realtime reference](https://gateway.docs.projectx.com/docs/realtime/)
still documents the event categories and fields without resolving the above
bootstrap/atomicity/sequence questions. No new guarantee was established.

The [project-x-py OrderBook documentation](https://project-x-py.readthedocs.io/en/latest/api/orderbook.html)
describes a thread-safe snapshot of the SDK's current local book; its example
uses a two-second wait before reading it. That does not establish an exchange or
provider snapshot-completion signal. This is primary evidence of the SDK's own
documented interface, not provider certification. We will not import that timing
heuristic or replace the adapter to make its readiness flag pass.

## How answers become acceptance evidence

Preserve the response date, source URL/ticket reference, responder's authority,
exact supported scope and applicable API/feed version. Never store credentials.
Keep inference separate from a provider statement. Do not promote all capability
flags from a general assertion that Level 2 is available.

| Answer area | Implementation/validation consequence |
| --- | --- |
| Bootstrap marker or supported completion procedure | Implement that exact boundary; test updates around it, acknowledgement ordering, incomplete startup, resets and timeouts. Waiting an arbitrary duration or reaching N levels cannot substitute. |
| Absolute/relative volume and zero semantics | Bind the mapping to that contract; test replacement/deletion, unseen-price zeros and bounded scope. Replay existing captures and preserve evidence of any differences. |
| Independent best notifications | Treat them separately if confirmed; retain disagreements as diagnostics rather than forcing cross-category atomicity. Atomic synchronization is not required if the supported independent semantics are explicit. |
| Scope/eviction/reset | Name the supported scope in every view/feature, implement its eviction/reset rules, and test edge-of-scope changes. A bounded book need not claim full exchange depth. |
| Sequence or supported continuity limits | Use the actual mechanism if provided. Otherwise document the limitation and evaluate whether bounded observed-state features are supportable; never relabel local receipt order as exchange order. Do not require an impossible zero-loss guarantee. |

After implementing supported rules, run the full suite, replay preserved input
through the same code, then perform a bounded live check with entries disarmed
and no order access: startup, at least one controlled reconnect, stale/disconnect
invalidation and fresh recovery. Capture source identity and compare only things
the protocol says are comparable. Preserve originals/backups. Authenticated macOS
remains a separate untested platform limitation.

If a required mechanism is unavailable, record that as a known limitation rather
than an unknown. Assess the feature-specific consequences. Any narrower M2
acceptance scope must be made explicit and approved; do not silently mark the
original phase accepted. Current authorization remains in force for finishing M2.

## Checkpoint

M2 remains not yet accepted; M3 has not started. This update is documentation
only. The last verified code result remains 449 passed / 0 failed / 0 errored /
0 skipped locally and in four Windows/macOS Python 3.11/3.12 CI jobs. Tests were
not rerun for this document-only change. No runtime artifacts are published.

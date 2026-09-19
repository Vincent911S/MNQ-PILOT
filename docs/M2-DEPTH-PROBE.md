# M2 increment 3: read-only ProjectX depth evidence

Authorized 2026-09-18, branch `codex/m2-depth-probe`, base `53524f7`.
The user is willing to obtain TopstepX Level 2 and test it. This does not
establish that the entitlement is active. Astra Medium owns the provider and
integrity design/review; Sol implements the bounded diagnostic and offline tests.

## Scope and dependency boundary

Prepare a standalone probe for the next controlled provider check. It does not
construct an order book, calculate features, or publish into the dashboard,
strategy, risk, execution, recording database or replay engine. It does not
modify `ProjectX` or the existing trade connection. Existing authentication and
active-MNQ discovery are reused without account or order requests.

M1 remains **CONDITIONALLY COMPLETE / LIVE VALIDATION PENDING**. Its candle,
historical/live handoff, reconnect and nonempty replay gates remain open. This
probe uses its own single connection and does not consume those application
paths. A successful capture cannot close M1 or certify an M2 adapter.

The provider-first decision supersedes further synthetic metrics. The user has
separate Bookmap Global platform and BookmapData CME subscriptions; those are
not Topstep entitlements. Bookmap's [API FAQ](https://bookmap.com/knowledgebase/docs/API#faq)
describes delayed futures development and non-display licensing requirements.
The current direction is to test ProjectX depth directly when locally enabled,
not implement a Bookmap bridge in this increment.

The user subsequently supplied the [project-x-py Data API documentation](https://project-x-py.readthedocs.io/en/stable/api/data.html)
as supporting evidence for consuming Level 2 through API tools. That SDK
documents depth consumption and an MNQ order-book example; the linked page is
not an authenticated entitlement check or an explicit Topstep add-on policy.
No SDK dependency or its book/analytics assumptions are adopted here. The
planned account-specific capture remains the test of actual delivery.

## Evidence, not inferred book semantics

[ProjectX documents](https://gateway.docs.projectx.com/docs/realtime/)
`SubscribeContractMarketDepth` and `GatewayDepth`. The probe retains only the
documented depth fields after validation, with separate local receipt identity
and time. Quantity fields are observations, not interpreted SET/DELETE commands.
Local receipt sequence is not an exchange sequence. An acknowledgement is not
proof of depth entitlement; observed updates are not proof of a complete book.

Snapshot completion, deletion rules, absolute versus relative quantities,
provider sequencing and reconnect/reset semantics remain unverified. Unknown
fields and provider error text are not persisted. Rejected payload counts must
be inspected: a rejected reset-shaped message may expose an assumption in the
probe rather than an error in the provider. No capability is promoted to ready.

Metadata includes schema version, bounds and a SHA-256 of the probe source
only, not a full application/build fingerprint. Provider timestamps are
normalized to UTC microseconds; finer original timestamp precision is not
retained. Local receive times are sampled when the socket receive returns,
shared by payloads delivered in that read. They are not hardware/network packet
timestamps. Receipt counters include rejected and foreign payloads so accepted
records may have gaps. These gaps are local filtering, not proof of exchange loss.

## Controlled live check: acceptance criteria defined before execution

Do not run automatically during implementation or offline CI. After the user
confirms Level 2 activation and local credentials are configured, use a fresh
output filename under the application's ignored `reports/` directory. Never
paste credentials into chat or pass them as command-line arguments. Keep the
dashboard entries paused; the probe cannot place orders and does not need the
Practice runner. Preserve all existing recordings and backups.

Run from `MNQ-Pilot/` with `TOPSTEPX_USERNAME` and `TOPSTEPX_API_KEY` already set
in that local process environment. The probe does not obtain credentials from
an open dashboard or save them. Windows command (choose a new output each run):

```powershell
& ./.venv/Scripts/python.exe -B -m pilot.depth_probe --connect --seconds 60 --max-events 1000 --output reports/depth-probe-01.jsonl
```

macOS equivalent, using that machine's own environment:

```sh
./.venv-macos/bin/python -B -m pilot.depth_probe --connect --seconds 60 --max-events 1000 --output reports/depth-probe-01.jsonl
```

These are future manual test commands, not executed provider checks. No
`--connect` means no authentication. Output is exclusive-create JSONL directly
under the working directory's `reports/`; other locations/nested paths are
refused. Hard limits are 300 requested seconds and 10,000 total observed
payloads (including rejected/foreign payloads), with at most 1,000 in one batch.
The duration deadline includes setup, but a blocking REST/connect call can
overrun it until its existing call timeout. Application framing caps do not
bound the WebSocket library's allocation before `recv()` returns. This probe
is for bounded trusted-provider diagnostics, not a hardened public endpoint.

1. Run one bounded capture during an active CME session. Verify the selected
   exact MNQ expiry against the user's DOM; do not substitute an NQ book.
2. Require a successful protocol handshake and matching subscription completion.
   Subscription rejection, timeout, malformed protocol, resource overflow or
   connection loss fails the transport check and must not be silently retried.
3. Require nonempty validated post-ack depth observations for the selected
   contract; compare observed prices and both quantity fields against the DOM.
   Zero messages is inconclusive for entitlement, especially outside a session.
4. Inspect pre-ack, malformed and foreign-contract counts. Any unexplained
   discrepancy blocks promoting this evidence to a book adapter. This diagnostic
   does not itself decide market-data correctness or depth completeness.
5. Verify clean socket closure and a final summary. Missing summary means an
   interrupted/incomplete artifact; retain it as such. Never overwrite a capture.
6. Do not infer reconnect continuity from two separate captures. Controlled
   reconnect/bootstrap evidence and provider clarification require a subsequent
   scope before live book integration.

Passing this check establishes only a usable evidence capture. It does not
certify complete depth, lossless delivery, feature readiness, live trading,
replay parity, or unrestricted recording/non-display rights.

CLI exit zero requires normal duration/event-limit termination, a matching
acknowledgement, at least one accepted post-ack observation, and no invalid or
foreign observations. Nonzero can indicate failure or inconclusive/empty data;
inspect the sanitized summary. A summary with unknown capability fields stays
unknown even when the command exits zero. Socket-close failures are explicit.

## Verification

Focused offline tests: **16 passed / 0 failed / 0 errored / 0 skipped**.
Full Windows Python 3.12.10 credential-free suite: **378 passed / 0 failed /
0 errored / 0 skipped**, 11.228 seconds. The runner clears broker credentials
and blocks external network. Log: `MNQ-Pilot/reports/m2-depth-probe-tests.log`
(ignored). Current-increment macOS CI is pending at commit time; no authenticated
Windows/macOS operation is claimed. No authenticated capture is part of this
increment. Existing databases/backups and trading behavior remain untouched.

Review tightened single-path cleanup, explicit close failure, late-frame
deadline rejection, receipt gaps, conservative CLI results and code identity.
Tests also cover fragmented/batched SignalR messages, pre-ack capture, sanitation,
output exclusivity, bounds, and the exact REST endpoint allowlist actually used
by this diagnostic (login and available-contract lookup only).

Files: `MNQ-Pilot/pilot/depth_probe.py`,
`MNQ-Pilot/tests/test_depth_probe.py`, `docs/M2-DEPTH-PROBE.md`,
`docs/SESSION-HANDOFF.md`, `docs/CURRENT_ARCHITECTURE.md`,
`docs/MIGRATION_ROADMAP.md`.

Next increment: controlled active-session Level 2 evidence capture after local
activation, followed by provider-semantic review. Astra Medium is recommended
for interpreting real depth and recovery. Do not start book integration or the
next major increment automatically.

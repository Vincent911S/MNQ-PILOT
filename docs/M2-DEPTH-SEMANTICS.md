# M2 depth semantics: offline evidence study

2026-09-21. Branch `codex/m2-depth-semantics`, based on `30a46d3`.
Scope: reproducible offline analysis of the preserved first MNQ depth capture.
No provider call, new subscription, runtime database access, strategy change or
production book adapter. Astra Medium designs/reviews the inference boundary;
Sol implements the bounded diagnostic and synthetic validation tests.

## Evidence and limits

Input is the ignored capture identified in [M2-DEPTH-LIVE-CHECK.md](M2-DEPTH-LIVE-CHECK.md),
SHA-256 `ec000d7f75b88e1b2456af8119f95bbbe9df63d1fcf68f99a91dc16c87753108`.
It contains 1,000 observations from one short connection to MNQZ6. The input is
read-only; no raw market recording or reconstructed price ladder is committed.

The [official ProjectX reference](https://gateway.docs.projectx.com/docs/realtime/)
identifies Ask/Bid, Reset and NewBestBid/NewBestAsk event categories. It describes
`volume` as total volume at a price level. This supports testing absolute size,
but the reviewed reference does not settle zero deletion, startup completion,
sequence guarantees or recovery. These are still evidence gates, not defaults.

Startup order in this sample is Reset, 97 Ask events, 96 Bid events, 193 Trade
events, NewBestAsk, NewBestBid, High, Low, then another Trade event. All except
Reset have year-0001 timestamps. Acknowledgement follows those 392 observations.
This is consistent with initial-state delivery; it does not establish that
every session uses the same ordering or that acknowledgement completes a book.
Never feed the startup Trade observations into fresh delta/volume calculations.

## Candidate rules compared

For diagnostic purposes only, type 6 clears both sides, types 1/2 mutate the
corresponding side, and types 9/10 provide best-price comparisons. Other event
types do not mutate these hypothetical ladders. No hypothesis declares ready.

| Hypothesis | Best-price matches | Mismatches | Crossed states after side updates |
| --- | ---: | ---: | ---: |
| `volume` is absolute; zero removes price | 85 | 0 | 0 |
| `currentVolume` is absolute; zero removes price | 0 | 85 | 0 (empty book) |
| `volume` is additive; zero removes price | 85 | 0 | 0 |

Best-price comparisons are against notifications from the same feed, not an
independent DOM or exchange reference. The additive and absolute interpretations
produce identical price membership but different quantities. Therefore matching
85/85 prices cannot certify the quantity rule. Comparing the candidate quantity
at each notification price against that notification's own `volume` is more
discriminating: absolute volume matches 85/85 quantities; additive volume matches
25/85 and disagrees on 60. This supports absolute quantities internally, but is
still the same provider stream rather than independent DOM verification.

An exploratory fourth rule (absolute volume, ignoring zero updates) produced
32 matches, 53 mismatches and 195 crossed states. This supports removal on zero
over ignoring zero for this sample, but cannot establish a universal deletion
contract. This fourth exploratory check is not part of the shipped three-way CLI.

Under the absolute-volume/zero-delete hypothesis, there are 264 inserts,
336 replacements, 69 removals of present levels and 21 zero updates for absent
levels. The latter include 12 prices never seen on that side and 9 previously
seen but already absent. Final hypothetical side counts are 97 bids/98 asks;
counts near 100 are not proof of a fixed provider depth limit or full depth.

## Consequences for architecture

- Keep the synthetic book unchanged. It intentionally rejects deletion of an
  absent level; mapping this capture directly into it would invalidate state
  21 times. A provider-specific policy needs its own evidence and tests.
- Preserve separate startup state, current observations and event-time validity.
  Year-0001 is structurally parseable, but it is not a fresh market timestamp.
- Preserve unknown continuity. Neither local receipt counters nor best-price
  consistency establish a provider sequence, absence of loss or replay parity.
- Do not infer aggressor side from a type-5 depth event. It is a separate
  category from GatewayTrade's buy/sell enum; no trade-flow features are added.
- The current capture is enough to reject naive mappings, but insufficient to
  promote a complete live book or enable strategy features.

## Next controlled evidence

Compare the exact MNQ expiry's DOM sizes with candidate absolute quantities;
test bootstrap/reset behavior on a new isolated connection and controlled
reconnect, preserving connection identity and keeping entries disarmed. A new
login may be needed because the previous launcher discards credentials.
Do not interrupt an unrelated dashboard or assume repeated independent captures
prove recovery. If the provider has no definitive snapshot-complete/sequence
signal, the architecture must represent that limitation explicitly rather than
substituting an arbitrary wait or message count.

M1 remains **CONDITIONALLY COMPLETE / LIVE VALIDATION PENDING**. Its candle,
handoff, application reconnect and nonempty replay gates are unchanged.

## Tool and verification

From `MNQ-Pilot/`, Windows:

```powershell
& ./.venv/Scripts/python.exe -B -m pilot.depth_semantics --capture reports/depth-live-20260921T224024Z-1fce7f68.jsonl
```

Use `./.venv-macos/bin/python` on macOS with a locally selected capture.
This CLI reads the input and emits aggregate JSON to stdout, with no writes,
authentication or network request. `ok: true` means analysis completed, not
provider acceptance: `ready` is always false and completeness/continuity remain
unknown. The frozen report dataclasses describe three hypothetical reconstructions;
none is published to the existing book or feature paths.

Limits: 64 KiB per JSONL line, 16 MiB total and 10,000 observations. The tool
requires one schema-1 ProjectX MNQ identity, consecutive receipt numbers, ordered
pre/post-ack phases, monotonic aware receive times, a successful final summary
with matching clean counts, nonempty post-ack data and consistent event-limit
termination. It rejects duplicate JSON keys, foreign identities, malformed or
truncated input, invalid numeric evidence and trailing records. It deliberately
rejects captures containing filtered records/gaps rather than fabricating inputs.
This is an evidence-study format validator, not authentication of the producer
or a general-purpose recording auditor.

The real capture reproduced all three comparisons above and retained its exact
SHA-256. Full Windows Python 3.12.10 offline suite: **389 passed / 0 failed /
0 errored / 0 skipped**, 11.025 seconds, including 11 semantics tests. The final
review added budget/termination consistency; four synthetic fixtures originally
claimed an unreached event limit and were corrected to duration termination.
The final full suite passed; no application failure or trading defect was found.
Current-increment macOS CI is pending at commit time. No authenticated test ran.

Changed files: `MNQ-Pilot/pilot/depth_semantics.py`,
`MNQ-Pilot/tests/test_depth_semantics.py`, `docs/M2-DEPTH-SEMANTICS.md`,
`docs/SESSION-HANDOFF.md`, `docs/CURRENT_ARCHITECTURE.md`,
`docs/MIGRATION_ROADMAP.md`. The original capture, runtime databases, synthetic
book, trading logic and execution remain unchanged.

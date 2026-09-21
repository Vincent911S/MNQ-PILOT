# M2 first real depth capture

Reviewed 2026-09-21 HST, on `codex/m2-depth-probe`, probe commit `0d097f6`.
The user reported activating TopstepX Level 2 and entered credentials locally
through the ignored launcher. One isolated read-only probe ran; no dashboard,
Practice runner, order endpoint, historical query or runtime database was used.

## Result: transport diagnostic passed; book semantics remain unverified

- Exact contract: `CON.F.US.MNQ.Z26` / `MNQZ6`, tick size 0.25.
- Metadata start: 2026-09-21 22:40:25.413148 UTC; finish 22:40:38.613901 UTC.
- Matching subscription acknowledgement received.
- 1,000 accepted observations, 0 invalid, 0 foreign; 392 before acknowledgement
  and 608 after. Termination: `max_events`, the configured 1,000-event limit.
- Final summary present, with no reported socket-close failure. All local
  receipt numbers 1–1,000 are consecutive; identities match metadata throughout;
  local receive times are nondecreasing and phase counts match the summary.
- Captured probe-source hash matches the checked-out probe. Source hash covers
  the probe only, not all application dependencies.

This confirms that this account delivered MNQ depth messages through the API
during this run. Generic capture capability flags deliberately remain unknown;
do not mutate the original artifact to promote them. No DOM comparison was
performed. This result does not establish full depth, exchange completeness,
lossless delivery, reconstructed-book correctness or continuous availability.

## Observations that constrain the next adapter design

The first observation is type 6 with a contemporary timestamp and zero numeric
fields. The other 391 pre-ack observations have year-0001 timestamps. They include
97 type-1 and 96 type-2 distinct price levels, 194 type-5 events, and one each of
types 7, 8, 9 and 10. All pre-ack `currentVolume` values are zero.

All 608 post-ack observations have 2026-09-21 timestamps. Their distribution:

| Type | Count | Zero volume | Zero currentVolume |
| --- | ---: | ---: | ---: |
| 1 | 252 | 46 | 252 |
| 2 | 245 | 44 | 245 |
| 5 | 28 | 0 | 0 |
| 9 | 40 | 0 | 40 |
| 10 | 43 | 0 | 43 |

The documented enum identifies 6 as Reset, 1/2 as Ask/Bid, and 5 as Trade.
See [provider review](PROJECTX-DEPTH-REVIEW.md) and its official reference.
An initial reset followed by old/default timestamps is consistent with startup
state delivery, but one capture does not prove an atomic snapshot or establish
the acknowledgement as a snapshot-complete boundary.

The probe's accepted count means structurally valid diagnostic observations,
not valid fresh feature inputs. Year-0001 timestamps cannot be treated as fresh
trades or relabeled with receipt time to imply event freshness. Startup type-5
events must not silently enter live cumulative delta or aggressor-volume totals.
Likewise, zero `currentVolume` on every observed Ask/Bid update shows why using
that field as the level quantity without verified semantics would be unsafe.
Zero `volume` is a deletion hypothesis, not a certified rule from this sample.

## Preserved local evidence

Capture (ignored, not committed or pushed):

`MNQ-Pilot/reports/depth-live-20260921T224024Z-1fce7f68.jsonl`

Absolute location:

`C:\Users\vince\OneDrive\Desktop\MNQ-Pilot-v0.7-Mac-Windows\MNQ-Pilot\reports\depth-live-20260921T224024Z-1fce7f68.jsonl`

SHA-256: `ec000d7f75b88e1b2456af8119f95bbbe9df63d1fcf68f99a91dc16c87753108`.
1,002 JSONL records: metadata, 1,000 observations, summary. No file rewriting,
deletion, quarantine or database migration occurred. The local credential
launcher is ignored and stores no credential values.

## Next gate and verification

Before a production depth adapter: establish startup completion, quantity and
deletion semantics, compare the same MNQ contract against DOM, and separately
verify reset/recovery across controlled reconnect. Preserve unknown provider
sequence/completeness; local counters cannot supply those guarantees. Astra
Medium remains appropriate for this design and evidence review.

M1 is still **CONDITIONALLY COMPLETE / LIVE VALIDATION PENDING**. This capture
does not validate candles, historical/live handoff, application reconnect or
nonempty application replay. The scheduled M1 follow-up was paused after its
first notification; its missing isolated-runtime setup still needs completion.

Code remains `0d097f6`. Exact code CI run 35413263220 passed all four Windows/macOS
Python 3.11/3.12 jobs, each **378 passed / 0 failed / 0 errored / 0 skipped**.
No trading behavior, runtime source, dependency or test code changed here.
Post-capture relevant offline tests: **16 passed / 0 failed / 0 errored /
0 skipped**, Windows, 0.036 seconds. Full suite was not rerun for documentation.

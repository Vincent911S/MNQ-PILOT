# M2 API-only depth validation — September 22, 2026

**Capture transport and bounded-batch fix passed. Book completeness/readiness
remain unverified.** Tested probe commit `7b680231d0119129ae583028c6e6ffaefd2d722b`.
No TopstepX browser session or DOM comparison was required during this capture.
No account/order requests, production book integration or trading changes.

## Capture evidence

- MNQZ6 / `CON.F.US.MNQ.Z26`, tick size 0.25.
- Metadata 11:59:54.837658 UTC; finished 12:00:54.089845 UTC.
- Subscription acknowledged; normal `completed_duration` stop, close succeeded.
- 8,987 accepted; 0 invalid; 0 foreign; 1,188 pre-ack, 7,799 post-ack.
- Largest batch 1,187; unprocessed terminal-batch remainder 0. This directly
  exercises and passes the former 1,000-payload failure boundary.
- 1,187 year-0001 timestamps; keep these startup observations separate from
  fresh flow. One Reset observed. No reconnect was exercised in this run.
- Strict offline analyzer passed identity, receipt sequence, phase/count,
  timestamp/bounds and successful-termination validation. Probe source hash
  matches the checked-out source. Source identity covers the probe module only.

## Quantity/price hypotheses

Across 1,190 best-price notifications:

| Candidate | Price matches | Quantity matches | Crossed states |
| --- | ---: | ---: | ---: |
| Absolute volume, zero removes | 1,189 | 1,188 | 0 |
| Additive volume, zero removes | 1,189 | 298 | 0 |
| Absolute currentVolume | 0 | 0 | 0 (empty ladder) |

Absolute volume remains strongly supported internally, not independently
certified. Final candidate ladder: 100 bids / 100 asks; this is not proof of
full depth. 284 absent-level zero updates still prevent naive use of the
strict synthetic book's delete rule.

Three post-ack discrepancies require follow-up, not silent correction:
- Receipt 1,562, 12:00:00.083994 UTC: best-bid quantity mismatch, price matches.
- Receipt 3,438, 12:00:08.885509 UTC: best-bid quantity mismatch, price matches.
- Receipt 7,653, 12:00:42.436785 UTC: best-ask price mismatch, quantity at the
  notification's price matches. A lower candidate ask remained present.

These are differences between the current reconstruction hypothesis and
same-stream best-price notifications. They do not establish provider loss or
an application trading defect. Timing/order/category semantics need examination;
do not reorder observations, overwrite quantities or declare ready to hide them.

## Preserved artifact and verification

Ignored capture: `MNQ-Pilot/reports/depth-api-20260922T115953Z-ce639a53.jsonl`.
Size 4,809,202 bytes. SHA-256:
`88fa8f3a3004d4ab31c08a1b05b0624bac3fc7ce773fddad1334f5136c2dc317`.
Source SHA-256:
`4fda10fe9346f58be919dab2d2a647c34ef369758c5934c13cc4c1e79a5587b3`.
Original and earlier captures are preserved; none are committed or pushed.

Exact-code CI run [35720292100](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/35720292100):
**400 passed / 0 failed / 0 errored / 0 skipped** in each Windows/macOS Python
3.11/3.12 job, matching local Windows results. No new tests needed for this
documentation-only evidence update. Authenticated macOS remains untested.

M1 remains accepted with its documented limitations. This M2 increment completes
bounded startup-capture handling and one API-only validation. Next proposed
increment: explain the three post-ack consistency discrepancies and validate
depth startup/reset/reconnect behavior; Astra Medium recommended. No production
adapter or order-flow feature yet. No further major increment starts automatically.

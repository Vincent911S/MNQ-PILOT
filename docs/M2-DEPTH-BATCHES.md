# M2 bounded startup depth batches

September 22, 2026. Follows the [blocked DOM attempt](M2-DOM-CHECK-2026-09-22.md).
User approved API-only validation; concurrent browser comparison is no longer
required to collect evidence. This does not claim independent DOM verification.

The standalone probe previously rejected batches over 1,000 observations before
subscription acknowledgement. It now accepts at most 10,000 payloads per batch,
matching the existing hard total-observation ceiling. Frame/partial-frame limit
increases from 256 KiB to 1 MiB, matching the unchanged receive-message byte cap.
Limits apply after the WebSocket library returns; not a transport allocation cap.

The requested capture budget still stops processing even inside a large batch;
there is no unlimited startup exemption. Time and pre-ack deadlines are checked
between payloads. Summary reports largest parsed batch and unprocessed payloads
in the terminal batch, including a rejected oversized batch. Metadata records
batch/frame caps. A prefix ending before acknowledgement cannot pass diagnostic
acceptance. Even a successful bounded capture is not proof of complete depth.

No production book, feature, strategy, execution, dashboard or database changes.
Schema-1 metadata/summary fields are additive; existing strict semantics analysis
continues to require successful acknowledgement, clean counts and post-ack data.
Local receipt sequence is never advertised as an exchange sequence.

Windows Python 3.12.10 full offline suite: **400 passed / 0 failed / 0 errored /
0 skipped**, 11.246 seconds. Three new regression tests cover a 3,000-event
startup followed by ack/live events, total-budget truncation inside a large
batch, and deadline expiry during batch processing. Existing oversized batch,
message/frame, sanitation, cancellation, authentication and close tests pass.
Updated-code macOS CI and real API-only validation pending at commit time.

Live acceptance: new exclusive output, 60-second attempt, 10,000 observations
maximum; matching MNQ contract, acknowledgement, clean post-ack observations,
normal bounded termination and close. Stop and report any bound or protocol
failure. Use the existing offline analyzer only after these gates pass. Preserve
prior captures. Account credentials stay local; no browser token reuse, account
queries, orders or session-limit bypass. API login may disconnect TopstepX UI.
Startup completion and depth recovery remain separate unverified semantics gates.

## Completed API-only verification

[September 22 result](M2-API-DEPTH-VALIDATION.md): 8,987 clean observations,
acknowledgement, normal duration stop, largest startup batch 1,187, no unprocessed
batch remainder. Exact-code CI passed 400 tests on all four jobs. The bounded
capture fix is verified; three post-ack hypothesis discrepancies and depth
recovery semantics remain follow-up work, with no book readiness promotion.

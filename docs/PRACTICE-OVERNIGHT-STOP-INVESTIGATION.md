# Overnight Practice stop investigation

October 6, 2026 HST. Read-only investigation of the overnight run that reached
observing at 02:28. No code, strategy, risk, execution or runtime evidence was
changed during this investigation; no provider connection or restart was made.

## Confirmed outcome

The run stopped at 02:35:54 HST with CONNECTION_FAULT / stopped_early, roughly
eight minutes after reaching observing. The feed fault was latched at 02:35:52
with `Missing event timestamp`, stage `market_message`. It did not run for the
approved six-hour maximum. This was not a duration, attempt-count or loss stop.

The hash-verified journal contains 150 broker readbacks, three candidate
observations, three entry-blocked events, one feed fault and a final record.
There are no entry plans, mutation intents or broker order IDs. Final readback
shows empty orders/trades/positions/working orders, zero attempts, unchanged
balance and reconciled flat. No reservation remains. Three prior daily attempts,
one prior loss and cumulative net +455.60 are not reset by this zero-order run.

## Reproduced feed failure

The last saved GatewayQuote contained bestAsk=31478.50 and lastUpdated, but no
timestamp or bestBid. The ask matched the immediately preceding valid quote.
Reconstructing the sanitized quote sequence through SmokeFeed.accept reproduces
`Missing event timestamp` on exactly this final update.

The earlier metadata-only fix skips quote messages without either BBO field.
This update includes bestAsk, so it enters the timestamp-required branch and
terminates the feed. lastUpdated has not been established as an interchangeable
event timestamp and must not silently replace it.

## Separate signal clock mismatch

Channel10 produced three short observations at approximately 02:31, 02:32 and
02:34 HST. Each was logged with RISK_SESSION_OR_FRESHNESS_GATE. Band and EMA
produced no candidate observations during this short run.

The signal timestamps exceeded their local observation-journal times by 67.833,
61.995 and 55.673 milliseconds respectively. CandidateRun sets the shared forward
signal receipt time to max(provider event time, local receipt time), while
entry_plan requires signal age between zero and two seconds. The market feed
separately tolerates up to one second of provider time ahead of the local clock.

An isolated replay of each retained signal against entry_plan at its local
observation time, with the preceding price check stubbed as valid, reproduces
`Signal expired` before account/risk sizing checks. The evaluation clock was
captured before that journal observation, so these signals also fail the
nonnegative-age condition at original evaluation time. The generic rejection
record does not prove whether another earlier check also failed; it does prove
that the recorded signals could not pass the current time gate.

## Next repair scope

1. Handle an untimed quote repeating already-known BBO values as a no-op only:
   preserve original side timestamps/receipt ages and diagnostics. Unknown,
   changed, malformed or invalid untimed prices must not be accepted as fresh.
2. Resolve the provider/local clock mismatch without using future information,
   weakening stale-data limits or changing frozen signal geometry. Prefer a
   bounded nonblocking wait until the existing signal timestamp is eligible,
   followed by fresh market/account/session validation. Reassess ownership,
   supersession and opposing-signal behavior before implementing deferred work.
3. Record fixed specific gate reasons instead of one generic rejection label.
4. Add regression tests and replay the preserved failure shape, then run the
   complete offline suite before any separately confirmed Practice restart.

This requires Astra Medium or higher: it crosses signal availability, clock
semantics and the execution entry boundary. The investigation did not implement
or certify a repair. The last implementation suite remains 945 Windows Python
passes; no full suite was rerun for this documentation-only investigation.
macOS and continuous provider trade management remain unverified.

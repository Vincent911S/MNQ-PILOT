# Combined Practice preparation - October 20, 2026

## Current conclusion

Combined Kronos/flow/Qwen Practice execution remains blocked. The code path is
implemented, but the latest live shadow is not sufficient engineering acceptance
evidence. This is separate from the research campaign's 5/15 eligible sessions.
Neither more sessions alone nor a profitable simulation arms a broker account.

Run `MNQ-Pilot/Check-Combined-Readiness.cmd` for a no-login, read-only report.
Equivalent command from the application directory:

```text
python -B -m pilot.combined_readiness
```

An explicit retained run may be selected with `--run <path>`. Without it, the
latest timestamp-named combined run is inspected. The tool summarizes the retained
live snapshot and checks any native replay with the same `validate_shadow_result`
used by Practice approval. It creates no permissions, manifests or reports by
itself. Exit code 2 means blocked; 0 means offline evidence is ready for a local
preview, never that orders are enabled. Invalid evidence blocks; arbitrary error
text is not echoed. The report always leaves execution authorization false.

## Reproduced stop

Run `combined-20261014T100522Z-4e3abdc9` stopped with
`QUOTE_SIDE_TIMING_INVALID`. In the published prefix of source
`orderflow-20261014T101325Z-329caff0`, the quote available at
`2026-10-14T10:40:29.800641Z` had an ask event age of 2.192641 seconds
and an ask receipt age of 1.548564 seconds. Bid event age was 0.628641 seconds.
Both prices were 30771.50/30772.00. The next quote, at 10:40:30.201641Z,
had both side event ages 0.633641 seconds and the same prices.

The fixed two-second side-age guard therefore explains this stop; it was not
missing model output. The source remains unsealed and is not promoted to a
completed capture. The later fresh quote does not retrospectively establish
broker fills, exchange continuity or a safe exit during the gap.

At the retained stop, Kronos had two attempts, one open position and two open
orders; Kronos/flow had one attempt, one open position and two open orders. Both
outcomes are censored. The full composite had zero attempts and was flat.
Those records remain untouched. They are not restarted or treated as account
budgets for a new run. These were simulated positions, not broker positions.

## Improvements delivered

Timing failures now retain the exact side ages, missing/stale/future classification,
two-second limit, availability time and number of unapplied buffered quotes.
Diagnostics are included in both status and immutable final evidence; raw
provider payloads are not copied. Invalid quotes still never reach the simulator.
The freshness threshold, source clocks, risk rules and broker behavior are unchanged.

The readiness tool exposes unresolved/censored live outcomes and the absence of
a nonempty, flat, uncensored matching-code full-composite replay. It lists the
remaining local account-preview, history/reconciliation and approval steps.
The report is informational and cannot be substituted for activation validation.

## Remaining sequence

October 20 follow-up: step 1 below is implemented as `shadow-quote-gap-v1`;
see `CONTINUOUS-RESEARCH.md`. Full Windows suite 1,237 passed / 22 skipped,
zero failures/errors (1,259 total); explicit native combined suite 93 passed.
Flat recovery and full synthetic round trips pass. Real forward full-composite
lifecycle/replay and local account gates remain pending. Original stop evidence
is preserved and is not reclassified as a successful run.

1. Design a separately reviewed degraded-quote policy before changing stop
   semantics. It must distinguish flat/no-order intervals from outstanding entry
   or exit exposure, suppress new entries during invalid quotes, preserve risk
   deadlines and attempts, and retain uncertain outcomes. Do not simply enlarge
   the age limit or fill simulated exits from stale prices.
2. Record fresh forward decisions and run a finalized native full-composite
   replay under matching code. Require nonempty fills, flat terminal orders and
   positions, and no censoring or unresolved decisions. Do not force a signal.
3. Run the combined read-only account preview, reconcile account history and
   reservations, then obtain exact local approval under the existing envelope.
4. Perform a bounded supervised Practice lifecycle check before claiming
   unattended operation. Keep native brackets and uncertain-outcome stops.

Code changes invalidate old complete-code bindings as designed. Use a fresh
experiment; do not rewrite a previous plan to make it pass. The old commit and
all local artifacts remain available for historical investigation.

Windows verification: full suite 1,237 passed, 0 failed, 0 errored, 13 skipped
(1,250 total). Explicit optional native combined suite: 84 passed, no failures,
errors or skips. These include repeated trades, native bracket exits, maximum
holding time, shared budgets, suppression and adapter boundaries with synthetic
inputs. They do not certify real provider behavior. macOS was not tested.
Initial sandbox-temp permission failures and an initial new-test fixture error
are retained in separate logs; final logs are
`reports/practice-readiness-{full,native}-final.log`.

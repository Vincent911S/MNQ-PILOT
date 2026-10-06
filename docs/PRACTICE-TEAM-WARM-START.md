# Practice team and historical warm-start — v10

Implemented October 5, 2026 HST on `codex/practice-strategy-desk`, from baseline
`6a92498`. The user approved the three-candidate Practice experiment and then
requested historical startup instead of waiting 16 minutes. Execution/state
review warrants Astra Medium or higher; prior user-selected High covers this
scope. Scoped helper/UI work was delegated to Sol and reviewed during integration.

## Frozen selection and one account owner

| Priority | Candidate | Identity | Direction | Warmup |
| --- | --- | --- | --- | --- |
| 1 | Band reversion 2.5R | cb7c153a766c62a6e1f9 | Short | 16 completed minutes |
| 2 | EMA30 pullback 3R | c400f70b8d0b6ec208ae | Both | 60 completed minutes |
| 3 | Channel10 breakout 2R | 5d2e460d5da92f815151 | Short | 16 completed minutes |

All share one live candle builder and CandleMarket feature store, reusing the
frozen research observation/signal functions. No strategy parameters changed.
Each new live completed-bar batch is risk/session/freshness filtered before
selection. Opposing **eligible** directions reject the whole batch. Agreeing
eligible signals use the fixed priority above. Rejections retain candidate ID
and reason. Suppressed signals expire; they are never queued for later entry.

The existing single state owner records active identity before order dispatch.
While pending, open or reconciling, all other candidates may observe but cannot
enter. Only complete fill/fee/balance evidence, terminal orders, no open exposure
and consecutive flat readbacks release ownership. An uncertain submission keeps
the reservation and owner; no automatic retries or competing entry are added.

Limits remain shared: 5–10 MNQ, $250 planned risk including pinned cost allowance,
$1,000 daily net-loss stop, $1,500 objective, three attempts/two losses per day,
virtual $50K/$2K drawdown with $200 reserve, 15-second entry expiry and 10-minute
maximum hold. The 120-minute execution clock still includes startup. Profit
objectives are not guarantees or orders to force trades.

Direction-aware native brackets, bid/ask marking and reconciliation now support
the approved EMA long side. The long signed stop matches the earlier separate
one-contract certification; the new multi-contract team is not yet certified.
Auto OCO remains required by the [official order API](https://gateway.docs.projectx.com/docs/api-reference/order/order-place/).

A found transport mismatch is corrected: the frozen signal generator rounds
fractional target ticks toward entry. A nine-tick Band stop has a 22-tick target,
not 23. Policy validation now agrees with that existing geometry. No widening,
stop/target retuning, new risk budget or production strategy dispatch is added.

## Historical startup and handoff

Thirty minutes can warm Band/Channel, but cannot satisfy EMA30's existing
60-candle requirement. The new team startup requests 90 completed one-minute
bars, by pinned contract: an earlier prefix plus the final completed minute.

1. Establish the live subscription and at least one real receipt, bounded to
   20 seconds. Choose the next future UTC minute as a fixed seam.
2. Retrieve completed provider OHLCV with partial bars excluded. Wait for the
   seam and use the existing bounded tail-publication retry. Startup budget is
   90 seconds after live establishment; an in-flight read retains the existing
   transport timeout. No broker mutation or account-readback batch overlaps it.
3. Validate price/timestamp/OHLCV structure, exact seam, and contiguous tail within
   the same futures trading day. Never bridge a missing minute or session boundary.
   Only the usable tail seeds features. Partial coverage can ready Band/Channel
   while EMA remains warming. Missing history starts cold; corrupt data halts.
4. Retain raw CSVs with unique names and journal their SHA-256/size manifests.
   Historical identity is based on the pinned provider request; candles do not
   acquire invented receipt/print identity. Real buffered receipts retain their
   own contract, connection, sequence, event and receipt timestamps.
5. Buffer real ticks during startup, bounded to 200,000 total. The existing
   10,000-event live queue is drained between requests and during waits; overflow
   faults rather than dropping data. A busy stream during a blocking HTTP read
   can therefore stop startup safely. No automatic reconnect is introduced.
6. Seed historical candles strictly before the seam. Process buffered live ticks
   only at/after it, checking continuity. Do not evaluate startup entries, and
   clear any catch-up observations before returning to the fresh live path.
   The next entry requires a newly completed live candle and all existing gates.
   A later stale/gapped receipt invalidates the seed and restarts cold warmup.

This usually replaces 16–60 minutes of waiting with a minute boundary plus API
latency, provided coverage exists. It does not promise instant readiness near a
session opening or during missing/stale data. OHLCV-derived EMA initialization
can differ from a short live-only prefix; this is a separately versioned cohort,
not an additional independent forward sample or a claim of provider parity.

## Local runbook and acceptance gate

Do not interrupt the existing v9 run to install this experiment, and do not open
another Topstep API/browser session while it owns the account. Review its final
flat/account result when it finishes; unresolved evidence blocks any new orders.

The new launchers are `MNQ-Pilot/Check-Practice-Team.cmd` (read-only) and
`MNQ-Pilot/Test-Practice-Team.cmd` (execution). Matching `.command` launchers
exist; macOS is untested. These use `--team` and the separate ignored
`reports/practice-runs/candidate-team-manifest.json`. The old manifest is not
expanded or rewritten. Create a **disarmed** team manifest once with:

```powershell
& ./.venv/Scripts/python.exe -B -m pilot.practice_candidate --team --prepare
```

After the previous run is reconciled, enter credentials locally in the read-only
team launcher. It observes for 60 seconds **after** history setup. Acceptance:
correct pinned account/contract; validated history seed or accurately partial
status; unique contiguous candle timestamps through the live seam; fresh live
receipts and account readbacks; zero mutation intents; retained history hashes;
flat final readback and unchanged balance. Inspect every unavailable/invalid
history reason before arming. No fallback is falsely called a warm-start pass.

Only after reviewing this exact preview, the account baseline and retained run
history may the local manifest be armed with current source hashes/expiry and
the dedicated Practice account. The execution launcher requires the explicit
`APPROVE TEAM <account ID> FIVE TO TEN MNQ` phrase. Startup rechecks approval after
history; entry freshness still requires a current reconciled broker readback.

## Verification and remaining limitations

Final verification: **888 Windows Python tests passed, 0 failed, 0 errored,
0 skipped; 43 JavaScript tests passed, 0 failed, 0 skipped.**
Tests cover deterministic priority/conflicts, independent candidate readiness,
shared limits, pre-dispatch/uncertain ownership, suppression expiry, long native
protection and flat reconciliation, historical tail validation, cancellation,
feed failure, immutable evidence, duplicate-free seam handling and no startup
orders. Existing full-suite behavior is retained.

Authenticated warm-start passed the bounded provider check recorded below.
Three-candidate fills/protection remain unverified. Existing source/UI process versions are not silently reloaded.
No runtime database schema/data change, live account activation, strategy
promotion, adaptive retuning or additional architecture phase occurs.

Changed implementation files: `pilot/practice_team.py`, `practice_warmup.py`,
`practice_startup.py`, `practice_candidate.py`, `practice_candidate_client.py`,
`practice_policy.py`, `practice_desk.py`; `dist/practice-desk.html`, `.css`, `.js`;
the four team launchers; `tests/test_practice_team.py`,
`test_practice_warmup.py`, `test_practice_desk.js`. Documentation: this report,
AGENTS.md, SESSION-HANDOFF.md, CURRENT_ARCHITECTURE.md, MIGRATION_ROADMAP.md and
PRACTICE-CANDIDATE-EXPERIMENT.md. No secret, recording or runtime artifact belongs
in the commit.

## Original run outcome observed during implementation

The unchanged v9 process stopped at October 5 14:09 HST at its first Band setup.
The recorded 17-tick stop produced the frozen 42-tick target; v9's ceil check
expected 43 and raised before entry-plan/intent dispatch. The v10 correction
above matches this observed failure, and tests include both 9- and 17-tick stops.
Hash-verified retained evidence has 39,211 receipts, 1,398 broker readbacks, one
candidate observation and no entry plans, mutation intents or acknowledgements.
FINAL has zero entries/trades and status review_required. It is not a fresh
flat certification: the reservation remains until a same-session read-only
account check satisfies the existing append-only zero-order resolver. No original
run artifact has been changed. The user has been asked to run that check locally.

Fresh read-only follow-up at 14:14 HST passed. The existing resolver verified
same-session unchanged account history/balance and no exposure, then appended
RESOLUTION.json and archived the original reservation bytes. Original FINAL is
unchanged; this is a reconciled zero-order failure, not a successful execution.
The user has been asked to run Check-Practice-Team.cmd next. The new local team
manifest is prepared with current source hashes and both approval flags false.

## Authenticated read-only warm-start acceptance

October 5, 2026, approximately 14:17-14:18 HST: Check-Practice-Team completed
normally, reason DURATION_LIMIT, reconciled flat, balance unchanged. It seeded
90 validated historical one-minute candles at the fixed 00:17 UTC seam, retained
2,099 real receipts (1,271 startup-buffered), and completed 19 broker readbacks.
There were zero candidate signals, entry plans, mutation intents or trades and
no feed faults or coverage resets. All three candidates reported sufficient
history. This confirms readiness/handoff, not a successful strategy entry.

The two historical CSV SHA-256 and byte counts match the hash-chained warm-start
event. Offline reconstruction using those exact historical rows and recorded
receipts produces 91 unique, consecutive completed-minute timestamps, matching
FINAL's feature count. Historical candles precede the seam and live aggregation
begins at it. No duplicate or missing completed minute occurred at this handoff.
The original runtime databases were not opened or changed.

The updated read-only server on port 18769 now returns all three candidate rows
and warm-start metadata; the obsolete read-only server was stopped without
interrupting any broker runner. Team manifest remains disarmed. Next is separately
locally armed bounded team execution with exact console consent; this provider
preview alone does not activate orders. Implementation is commit 1055a22, with
this acceptance evidence published in a follow-up documentation commit.

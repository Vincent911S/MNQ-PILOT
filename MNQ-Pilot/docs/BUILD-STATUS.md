# Version 0.4.0 — current build

Mac and Windows source package with isolated tick/candle backtesting, ProjectX historical downloads, CSV import, saved comparisons, and offline candidate evaluation. 112 automated tests pass on Linux; macOS launchers pass shell syntax checks. Actual macOS UI/launcher behavior and authenticated historical requests require local verification. See the root README for current setup.

---

Historical build notes below:

# Build status — v0.1.0

Built September 10, 2026.

## Verified in the build environment

- **51 automated tests passed** using Python's unittest framework.
- Long and short TP1 calculations: eight contracts with a 25-point favorable move give $400 whole-position gross; selling four realizes $200 gross.
- Planned risk includes round-trip fees and adverse execution reserves; size rounds down to an even number.
- Runner stops move to cost-adjusted breakeven after TP1 and never widen.
- Gaps can exceed planned risk; the simulator reports those losses rather than clipping them.
- Intraday realized/unrealized risk checks, winning-day entry locks, EOD floor progression, DST, early-close and blackout behavior.
- Restart never silently re-arms a recovered open paper position.
- Mock ProjectX tests: native OCO payloads, account restrictions, order rejection despite an order ID, uncertain transport without placement retry, native TP1 stop updates, and flattening when protection is missing.
- HTTP tests: dashboard and assets serve; state is paper-only; cross-origin requests and missing session tokens are rejected; invalid settings do not mutate configuration.
- JavaScript syntax check passed. Python source compilation passed.
- End-to-end CLI replay processed **2,700 synthetic trade prints** and produced a journal. This fixture is for software exercise, not an estimate of expected return.
- Candidate-model tests use chronological date partitions and exclude demo data. The resulting test models are not shipped or activated.

## Not verified / still required

- No Topstep API key was provided. No authenticated network connection or broker order was attempted.
- Windows launch scripts and Windows keep-awake behavior have not been executed on your PC. Python code and tests ran in Linux.
- No browser interaction or visual QA was performed. HTTP and JavaScript checks do not establish layout quality in every browser. The optional read-only WebMCP integration had no supported browser context for validation.
- Actual native bracket linkage, asynchronous fills, cancellation races, timing, account metadata and data-feed behavior need Practice validation. Missing `simulated` metadata or an unrecognized Practice account name intentionally prevents order writes; adjust only after verifying the actual account schema and identity.
- No real historical data, paid depth data, calibrated confidence model or proven trading edge is included.
- Complete skipped-setup labeling, full walk-forward policy replay, model promotion, learned target ranking, multi-day native XFA accounting, payout reconciliation and XFA execution are future work.
- Practice uses polling, conservative partial-fill aborts and one reviewed session per launch. The local dashboard does not manage the separate Practice console.

## Recommended first use

Run **Start-Pilot.cmd** and explore synthetic replay. Then run **Connect-Topstep-Data.cmd** to verify credentials, account metadata and the live feed locally without broker orders. Use real data for replay and record uninterrupted sessions. Keep initial Practice broker tests supervised. Do not use this release to trade an XFA while asleep.

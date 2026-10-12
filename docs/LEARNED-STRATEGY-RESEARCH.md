# Learned research foundation - October 11, 2026 HST

Status: **offline integration implemented; strategy validation not complete**.
User approved Kronos research and a Nautilus offline prototype, continued session
collection, and unchanged live trading. Astra High was selected for research and
integrity review. This extends the existing architecture; it does not replace it.

## Implemented boundary

`pilot.learned_data` produces versioned candle evidence from an explicitly selected
finalized market-only capture or user-declared dated-contract CSV. Capture imports
use the existing integrity audit, typed receipts and Market candle builder. First
and terminal partial candles are excluded. Completed candles become available at
the receipt of the next trade that closes them. CSV availability is explicitly an
assumed bar-close time, not observed historical receipt time. Imports conserve the
original files and recheck source digests. Unknown/continuous contracts, malformed
prices, non-integral volume, duplicate timestamps and premature availability fail.
Neither input type acquires an independent holdout label.

`pilot.kronos_research` runs a frozen local Kronos-small model against contiguous,
same-futures-session candle prefixes. Context is 16-512 bars, horizon 1-30 bars,
paths 1-16, attempted windows 1-256, with a combined 8,192 forecast-step budget.
Defaults: 128 context, 5 horizon, 5 stride, 4 paths, 32 attempted windows, seed 1729.
Each sample gets its own recorded deterministic seed derivable from plan/order;
paths are retained individually rather than averaging away uncertainty upstream.
Only past prices and future timestamps reach the predictor. Price targets reach
evaluation afterward. UTC calendar features and an explicit OHLC-mean times
contract-volume amount proxy are used; this proxy is not exchange turnover.

Missing intervals and session boundaries reject windows, with reasons retained.
A next-trade receipt can arrive after the first target candle begins; it must be
before that candle closes. Only the final close is scored, not future high/low or
a hypothetical entry at the target open. Inference latency is measured but no
latency-adjusted execution is modeled. Futures-day labels reuse `domain.trading_day`;
they do not independently verify holidays, exchange hours or contract expiration.

Plans, model metadata, individual forecasts, baseline forecasts, exclusions and
failures are retained in new output directories. Input, source code and result
digests bind the run. Metrics are close MAE versus persistence and linear drift.
Sample-up shares are explicitly uncalibrated. Frozen model pretraining overlap
is unknown, so these results are exploratory, not certified out-of-sample alpha.
No model weights are updated in this increment.

`pilot.nautilus_offline` uses the actual pinned BacktestEngine in an isolated SIM
venue. A fixed one-contract buy/hold/exit policy verifies plumbing only; it is not
a discovered strategy. Requests require completed candles, and fills must occur
strictly later on subsequent bar availability. Native commission accounting and
a separately labeled slippage sensitivity are retained. Gaps and cross-session
input are rejected. Final open orders/positions remain open or unresolved rather
than being silently closed. Instrument activation/expiration and the $100K
simulation balance are explicit placeholders, not verified exchange/account rules.
OHLC synthetic price paths do not establish intrabar ordering, queue position,
Topstep parity or fill realism. Kronos forecasts do not control this policy.

The normal app, broker adapters, risk controls, Practice manifests, production
strategies and current research cohort are unchanged. No new live imports, model
promotion, credential prompts or order permissions are added.

## Separate installation and launchers

Windows: run `MNQ-Pilot/Setup-Learned-Research.cmd` once, then
`MNQ-Pilot/Learned-Research.cmd`. This machine is already set up and tested.
The menu imports evidence, runs a forecast benchmark, or runs the simulator check.
For a short integration check, choose 16 context candles explicitly; the normal
128-candle default will correctly refuse a 29-candle sample as insufficient.

macOS: `bash Setup-Learned-Research-macOS.sh`, then
`bash Learned-Research-macOS.command`, from `MNQ-Pilot/`.
**macOS execution is untested.** Both workflows require Python 3.12, leave the
core environment alone and use an ignored `.venv-learned` directory. Windows
uses PyTorch's CPU wheel index; macOS uses its platform wheel. They never copy
virtual environments between operating systems. Dependency installation and
pinned public model downloads need network access; later inference is local.
An incomplete assets directory is retained and must be inspected; setup does not
overwrite it. Preserve failures and choose a new directory for manual retries.

Key tested dependencies: NautilusTrader 1.231.0, torch 2.8.0+cpu, numpy 2.3.3,
pandas 2.3.3, huggingface_hub 0.33.1, safetensors 0.6.2, einops 0.8.1,
tqdm 4.68.4 and tzdata 2026.5. The last two satisfy Nautilus requirements;
Kronos's older tqdm pin conflicts, and the core timezone package remains separate.
Direct pins live in `requirements-learned.txt` and setup scripts; resolved Windows
transitive versions are retained locally in `reports/learned-research/environment-freeze.txt`.
This is not a cross-platform transitive lock.

Kronos code: `67b630e67f6a18c9e9be918d9b4337c960db1e9a`.
Kronos-small: `901c26c1332695a2a8f243eb2f37243a37bea320`.
Kronos-Tokenizer-base: `0e0117387f39004a9016484a186a908917e22426`.
Assets are fetched from pinned official URLs, saved under `.venv-learned/kronos-assets`,
and verified against a local hash manifest before use. Safetensors and local model
construction avoid pickle and implicit model-hub downloads. The local manifest
detects accidental changes, not a malicious rewrite of both assets and manifest.
Weights, third-party source, datasets and reports stay out of Git.

## Real-data integration evidence

Source: `reports/orderflow/orderflow-20261011T234211Z-3648ec97`.
Export: `reports/learned-research/oct12-candles.json`: **29 completed MNQZ26 candles**,
SHA256 `57f1c606faaa56b811c4d0427a29694de37f292341bfe430860569c80d70a757`.
Original capture integrity was audited before and rechecked after extraction.

Final forecast run: `reports/learned-research/kronos-oct12-final`.
16 context, 2-bar horizon, stride 2, 2 sampled paths, 4 windows, CPU, seed 1729.
Repeated inference produced identical paths and predictions (excluding timing).

| Forecast | Mean absolute close error, points |
|---|---:|
| Kronos | 4.203857421875 |
| Last-close persistence | 3.4375 |
| Linear drift | 3.2791666666662422 |

**Kronos underperformed both baselines in this tiny integration check.** This is
one exposed session, four windows, and no trading P&L. It does not select a model
or support a profitability claim. Earlier smoke/repeat evidence is preserved.

Simulator: `reports/learned-research/nautilus-oct12-smoke`, 29 same-source bars,
hold 3, one simulated contract, commission $0.75/side. Two simulated fills,
buy 31,272.00 then sell 31,264.50, flat cache, zero open orders/positions.
Gross -$15, native net -$16.50; separate one-tick/side sensitivity net -$17.50.
These are deliberately mechanical plumbing results, not strategy performance.

## Validation and changed files

Windows core: 1,091 passed, 0 failed/errors, 2 skipped (1,093 total). Isolated
Nautilus: 9 passed, 0 failed/errors/skipped. JavaScript: 75 passed, 0 failed/skipped.
Native tests
are opt-in with `MNQ_NAUTILUS_SMOKE=1` in `.venv-learned`; the core suite intentionally
skips those two cases because it must not require the optional heavy runtime.
Tests cover causal input, bad identities/timestamps/data, gaps, rollover, resource
bounds, failure preservation, source mutation, asset tampering, native fill timing
and fees. Two stale Python UI assertions from the preceding dashboard change were
updated for the cache-busting URL and current decorative-animation wording.

Application additions: `pilot/learned_data.py`, `kronos_setup.py`,
`kronos_research.py`, `nautilus_offline.py`, `learned_workbench.py`;
`requirements-learned.txt`; the four setup/workbench launchers above.
Tests: `test_learned_research.py`, `test_nautilus_offline.py`, `test_visual_frontend.py`.
Documentation: this report, `TRADINGAGENTS-ASSESSMENT.md`, `SESSION-HANDOFF.md`,
`CURRENT_ARCHITECTURE.md`, `MIGRATION_ROADMAP.md`, and root `AGENTS.md`.

## Next research gates

1. Continue independent session captures: verified original cohort is **3/15
   distinct futures sessions, 87 labels, 12 more needed**. Its method is unchanged;
   repeated benchmarks do not increment that count. The existing reminder remains.
2. Obtain substantially longer explicitly identified historical candles, including
   session/roll handling, for forecast baselines and chronological evaluation.
   Thirty-minute depth samples are not a substitute for broad historical coverage.
3. Freeze a cost-aware forecast-to-candidate rule and evaluation protocol before
   connecting Kronos outputs to simulated trades. Compare ablations and costs;
   fit/selection, calibration and untouched later evaluation must remain separate.
4. Evaluate fine-tuning and later frozen forward shadow only after adequate data.
   Preserve unsuccessful trials; model promotion remains a separate approval.
5. Consider the TradingAgents-inspired research supervisor described separately.
   Actual paid/local LLM service activation and any new execution link are not
   included in this completed integration.

## Upstream references

- [Kronos repository and method](https://github.com/shiyu-coder/Kronos), MIT;
  [model card](https://huggingface.co/NeoQuasar/Kronos-small).
- [NautilusTrader](https://github.com/nautechsystems/nautilus_trader), LGPL-3.0;
  [backtest execution flow](https://nautilustrader.io/docs/latest/concepts/backtesting/execution-flow/).
  Keep third-party notices with redistributed dependencies; none are vendored here.

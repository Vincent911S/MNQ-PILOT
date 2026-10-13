# Combined learned strategy and disarmed Practice implementation

October 12, 2026 HST. Branch `codex/tradingagents-supervisor`, following `b0b284a`.

## Final real-capture verification - 18:15 HST

Implementation checkpoint `ed4d239`; the following follow-up supersedes the
in-progress real-capture notes and test counts later in this report.

Capture `orderflow-20261013T033427Z-4d680f1e` ended normally at 04:04:30 UTC:
329,422 receipts, orders disabled, SHA-256
`d7490b77c00d6f64ff2a78974a03fbd3364e341934004d060f68f1e904490127`.
All 18 frozen cycles completed actual Kronos plus six Qwen roles. Replaying the
same source adds no independent evidence and does not add an eligible session.

The first native replay failed on one harmless equal-availability quote pair:
raw lines 286785/286786, both available 04:00:55.848002 UTC, bid/ask
30672.75/30673.25. Of 12,713 transitions, 12,712 increased, one tied, none regressed.
The repair retains both records; distinct-price ties and regressions still reject.
Separate evaluator versioning preserves the original forward decision-code pins.
The failed replay `replay-5f569119f16c4ff4813ac7c945ac50e6` remains untouched.

Successful native result: ignored
`MNQ-Pilot/reports/combined-shadow/combined-20261013T034608Z-4d5db9c7/replay-1d6411f6d6874ab1bbadfe6d4423a1b7/result.json`.

| Variant | Forward candidates | Simulated attempts/fills | Outcome |
| --- | ---: | ---: | --- |
| Kronos | 11 | 1 / 1 | Six-MNQ short at 03:59:11; still open at capture end, censored |
| Kronos + flow | 1 | 0 / 0 | Price had moved beyond reference tolerance |
| Kronos + flow + Qwen | 0 | 0 / 0 | No complete agreement; Practice acceptance blocked |

The Kronos-only entry retained two simulated protective orders and one position
at sample end; about five minutes of follow-up precede the existing ten-minute
hold limit. Its reported settled net of zero is not total trade P&L or a flat exit.
Seven other Kronos signals failed reference-price tolerance; three were suppressed
while ownership remained active. Full-composite rejection counts: below cost 5,
flow/depth disagreement 10, Qwen mismatch 1, forecast-path disagreement 2.

The actual approval validator returned `Nonempty, flat, uncensored native
composite shadow required`. No manifest was armed and no broker orders sent.
The observer stopped gracefully, with no owner file remaining. Browser inspection
confirmed completed simulation, stale retained decisions and disabled execution.

Follow-up tests: Windows **1,190 passed / 0 failed / 0 errored / 7 skipped**
(1,197 total), optional combined **52 passed / 0 failed / 0 errored / 0 skipped**.
The seven core skips require the optional native runtime. Prior unchanged JS 81
passed and existing optional native 9 passed. Logs:
`reports/combined-tie-full-acceptance.log`,
`reports/combined-native-tie-acceptance.log`,
`reports/combined-real-native-replay-tie-fixed.log`. macOS remains untested.
Independent review accepted the evaluator provenance design; native tests confirm
no same-timestamp fill, no input rewriting and strict regression rejection.

Exact follow-up files: `MNQ-Pilot/pilot/combined_native.py`,
`combined_replay.py`, `combined_practice_setup.py`; tests
`MNQ-Pilot/tests/test_combined_shadow.py`, `test_combined_replay.py`; documents
`docs/COMBINED-SHADOW.md`, this report, `docs/SESSION-HANDOFF.md`,
`docs/CURRENT_ARCHITECTURE.md`, `docs/MIGRATION_ROADMAP.md`.

Next: another current-code, market-only combined run; preserve every rejection
and wait for a qualifying complete simulated trade. No strategy threshold,
account risk limit, broker execution behavior or existing candidate was changed
by this replay repair. Fresh read-only preview and local arming remain later gates.

## Implemented

Kronos and the local Qwen team now share a causal, immutable market snapshot.
The frozen deterministic policy compares forecast-only, forecast/flow and
forecast/flow/Qwen variants. Nautilus consumes their recorded forward decisions
for native quote simulation. The Master Desk projects matching model, decision,
risk-boundary and native-replay status. Public publication discovery adds a
bounded hypothesis queue; it does not install code or change policies.

The separate Practice runner routes the full composite through the existing
account manager, risk checks, durable intents and native bracket reconciliation.
It owns one shared market connection and a bounded research handoff queue.
Its manifest starts disarmed and cannot inherit permission from earlier candidate
or overnight manifests. It preserves prior account outcomes and all limits.

The startup seam is repaired with one completed historical request after the
first live minute closes. Its separate availability/hash sidecar is used only
after it exists. Neither original historical data nor raw receipts are rewritten.
See [protocol, limitations and launch procedure](COMBINED-SHADOW.md).

## Review and verification

An independent scoped execution/integrity review found two defects in the new
code before activation: stale replay-decision approval binding and an old healthy
snapshot surviving a later source/depth fault. Both were fixed and re-reviewed.
Tests verify changed/additional decision evidence requires a new replay, result
and replay-plan hashes match, contract/code identity is pinned, and current faults
prevent dispatch through the existing before-entry callback.

Additional integration checks cover the shared reader's reset protocol, actual
receipt-prefix chronology, bounded shared-feed ownership/cleanup, rejected or
suppressed decisions, no queued delayed entries, signed long/short brackets,
permanent failure behavior and Windows status-file contention. The live check
identified truncated model output; compact generated/validated JSON retains the
existing token/time budgets and rejects incomplete responses.

Actual local components: native Nautilus 1.231.0 executes bracket scenarios,
subsequent-quote fills, gap-stop losses, no-next-quote censoring and successive
verified flat exits. Kronos runs four seeded five-minute paths from real 128-bar
history. These are plumbing checks, not proof of alpha or provider execution.

Final offline verification:
- Windows core suite: 1,193 total; 1,188 passed, 0 failed, 0 errored, 5 skipped
  (optional native checks outside the core environment).
- Optional environment combined suite: 48 passed, 0 failed/errored/skipped,
  including the three actual native combined scenarios. These overlap the core
  suite and are not 48 additional independent tests.
- Existing optional Nautilus suite: 9 passed, 0 failed/errored/skipped.
- JavaScript: 81 passed, 0 failed/skipped.
- macOS was not run. GitHub Actions remains manual-only.

Ignored logs: `reports/combined-final-acceptance.log`,
`reports/combined-native-acceptance.log`, `reports/combined-native-existing.log`,
`reports/combined-js-final.log`. The status-file tests reproduce a real Windows
open-reader conflict and prove permanent permission failures still propagate.

Live market-only capture: `orderflow-20261013T033427Z-4d680f1e`, contract
`CON.F.US.MNQ.Z26`, connection `6bcbc207dc604899be009d485158ff41`.
It downloaded 334 completed same-session bars with zero missing minutes.
The 03:34 UTC startup minute was recovered and available at
`2026-10-13T03:35:02.445576+00:00`. Bridge CSV SHA-256:
`4e93d506553f08c4619953e26198c0ad509c1a6cd9cf9984337899b452ba900e`.

Current frozen experiment: `combined-20261013T034608Z-4d5db9c7`.
Real review `team-20261013T034643Z-92bf3e0a` completed at approximately
03:47 UTC using 128 continuous candles including the bridge, actual Kronos
inference and all six Qwen roles. The browser visibly showed the matching
forecast, reports and deterministic decisions. At that observation the manager
was mixed, so the full composite was rejected even though component variants
produced shadow candidates. Rejection is not an execution failure.

Earlier experiments and failed cycles remain archived. No old model call was
replayed as if newly available. Native verification of finalized real forward
decisions remains a separate gate, followed by fresh read-only account preview
and exact local execution consent. No Practice launcher was armed or run.

## Files

- New modules: `combined_policy.py`, `combined_forecast.py`, `combined_native.py`,
  `combined_shadow.py`, `combined_replay.py`, `combined_discovery.py`,
  `research_history_bridge.py`, `combined_practice_policy.py`,
  `combined_practice_feed.py`, `combined_practice_run.py`,
  `combined_practice_setup.py` under `MNQ-Pilot/pilot/`.
- Modified modules: `orderflow_collect.py`, `practice_candidate.py`,
  `research_live.py`, `research_team.py` under the same directory.
- New launchers: `Start-Combined-Shadow.cmd`, `Prepare-Combined-Practice.cmd`,
  `Check-Combined-Practice.cmd`, `Test-Combined-Practice.cmd` in `MNQ-Pilot/`.
- UI: `MNQ-Pilot/dist/desk.js`, `MNQ-Pilot/dist/index.html`.
- New tests: `test_combined_shadow.py`, `test_combined_practice.py`,
  `test_combined_replay.py`, `test_research_status_publication.py`.
  Modified tests: `test_research_team.py`, `test_research_live.py`,
  `test_visual_frontend.js`, all in `MNQ-Pilot/tests/`.
- Documentation: `AGENTS.md`, `docs/COMBINED-SHADOW.md`, this report,
  `docs/SESSION-HANDOFF.md`, `docs/CURRENT_ARCHITECTURE.md`,
  `docs/MIGRATION_ROADMAP.md`.

Existing production candidates, account risk limits and broker order semantics
are unchanged. The new explicitly approved composite is a separate experiment.
No funded/live activation, automatic strategy promotion, security-setting change,
runtime database migration or macOS certification is implied.

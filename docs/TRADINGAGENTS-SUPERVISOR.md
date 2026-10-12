# Local research supervisor - October 11, 2026 HST

## Completed scope

The user approved a TradingAgents-inspired supervisor alongside Kronos and
Nautilus, then explicitly authorized downloading Ollama and Qwen. This implements
original MNQ analyst/debate/manager orchestration inspired by that framework; it
does not install or execute the upstream TradingAgents trading graph.

The workbench now offers (5) review matching saved runs and (6) run the shared
candle -> Kronos -> Nautilus -> analyst team workflow. These remain distinct
forecast and plumbing experiments, joined by source digest, not a claimed
profitable forecast-driven policy. Core trading, Practice, risk and order behavior
are unchanged. No paid service, credentials, broker orders or live promotion.

## Evidence and model boundaries

- Explicit matching candle input, exact method/policy versions and artifact hashes.
  Recompute forecast MAE from retained predictions; reject mismatched inputs,
  future outcomes, changed files, failed runs and unsupported policies.
- Six sequential roles: market evidence, Kronos, Nautilus, bull, bear, manager.
  Strict JSON has stance, summary, evidence IDs, uncertainties and next tests.
  Invalid citations/action fields fail; original responses and failures are kept.
- The manager can see one verified prior completed proposal, labeled unvalidated.
  This is prompt memory, not weight training or measured learning from outcomes.
- This is post-run review with known outcomes. Never replay these reports as
  information available to past trades. News is unavailable unless actual retained
  dated documents exist; no news subscription or collection is silently activated.
- Twelve calls per UTC day, six per cycle; 1,024 output tokens/call, 90 seconds/call,
  540 seconds/cycle. Input is capped at 14,000 UTF-8 bytes within 16,384 context.
  Reservations conservatively use input bytes plus output allowance, not measured
  tokenizer usage. An exclusive durable lock prevents overlapping jobs. Unknown
  completion retains the lock: no automatic retry, reset or model restart.
- The adapter uses only dedicated loopback 127.0.0.1:11435, cloud disabled, one
  loaded model and one inference at a time. It has no shell, broker or web tools.
  Hash-pinned alias and binary digest are verified. The normal app has no new
  heavyweight dependencies. Ollama unloads idle weights after two minutes.

## Actual Windows setup

Portable Ollama **0.40.3**, Qwen **qwen3.5:9b**, RTX 5070 Ti Vulkan inference.
Installed outside OneDrive/Git at `%LOCALAPPDATA%/MNQ-PILOT`:

- `ollama-v0.40.3/ollama.exe` and CPU/Vulkan libraries/licenses
- `models/`: downloaded model blobs
- `research-model.json`: local model/runtime pins (no credentials)
- `ollama-service.log`, `qwen-pull.log`: local runtime/setup evidence

Pinned alias: `mnq-research:qwen35-9b-56671c2ab938`.
Model digest: `56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90`.
Binary SHA256: `61b44cfb6d3aa2393a4a731af33c9329bedd58b1c454bdebd185d4a607d0303d`.

Large official GitHub archive downloads repeatedly timed out. Preserved partials;
selected CPU/Vulkan components were fetched from that same official HTTPS ZIP and
checked against its entry CRCs, with local per-file SHA256 inventory saved in
`component-install.json`. **The whole ZIP SHA256 was not verified.** CUDA bundles
were not installed; Ollama positively detected the RTX 5070 Ti through Vulkan.
Ollama's model pull completed its own SHA256 verification. No auto-updater installed.
macOS installation and inference remain untested; this is a verified Windows setup.

## Real local inference evidence

Both runs use the unchanged 29-candle MNQZ26 dataset and matching preserved Kronos
and Nautilus artifacts from `reports/learned-research/`.

1. `team-20261012T013604Z-1c0d9887`: six actual calls, completed in about 54 seconds.
   Manager returned `no_proposal`, but speculated about outdated weights without
   supporting evidence. Original output remains preserved, not silently corrected.
2. `team-20261012T013740Z-a1699f3a`: six calls with clarified evidence-only prompt,
   completed in about 17 seconds. Manager again returned `no_proposal`; explicit
   frozen-weight/separate-experiment limits retained. Reports remain repetitive;
   independent specialist value and debate benefit are **not established**.

Both returned structurally valid outputs with actual evidence references. Human
review still rejects unsupported causal interpretations and treats every proposed
experiment as unapproved until its protocol is reviewed. No models were updated.
All twelve UTC-day calls were consumed by these two checks; reservations remain.
Do not delete them to obtain extra calls. Opening the UI never consumes a call.

## Dashboard and operation

Use `Learned-Research.cmd` (Windows) and choose 5 for existing evidence or 6 for the
full offline workflow. Enter explicit input paths and choose local Qwen inference.
The Master Desk has a separate Research team panel with six clickable reports,
source/model identity, benchmark metrics, debate and manager proposal. The existing
Research node shows team status. Current team outputs are detached from archived
chart frames; no current report is overlaid as historical evidence. The separate
scheduled M7/news service can remain disabled without hiding these local results.

Read-only preview: `http://127.0.0.1:18772/`, isolated viewer database with every POST
blocked. It reads actual saved team evidence; other empty viewer panels do not
represent live trading. Normal app receives the feature on its next restart.
A preexisting server bug rejected versioned static URLs; asset routing now uses
the parsed path so cache-busted dashboard scripts load correctly.

## Verification

Windows full core suite: **1,111 passed, 0 failed, 0 errored, 2 skipped** (1,113 total).
The skips are existing optional native Nautilus tests. New targeted team/adapter
suite: **19 passed**. Optional research environment: **28 passed, 0 failed, 0
errored, 0 skipped**, including native Nautilus and the new supervisor. Frontend: **78 passed, 0 failed, 0 skipped**. Browser verified
actual saved reports, clickable inspector, Research node and narrow layout, with
no console errors. These checks do not certify macOS or strategy performance.

First full-suite attempt had one existing intermittent archive mutation fixture
failure. Immediate Windows writes shared an mtime; the isolated rerun passed. The
fixture now explicitly advances mtime, making its metadata-cache mutation check
deterministic. Production archive checks were not changed: initial full hash plus
cached file identity/size/mtime are not tamper-proof against preserved timestamps.

## Exact changed files

- `AGENTS.md`
- `MNQ-Pilot/pilot/research_team.py`
- `MNQ-Pilot/pilot/research_team_evidence.py`
- `MNQ-Pilot/pilot/research_team_model.py`
- `MNQ-Pilot/pilot/learned_workbench.py`
- `MNQ-Pilot/pilot/server.py`
- `MNQ-Pilot/dist/index.html`
- `MNQ-Pilot/dist/desk.js`
- `MNQ-Pilot/dist/style.css`
- `MNQ-Pilot/tests/test_research_team.py`
- `MNQ-Pilot/tests/test_visual_frontend.js`
- `MNQ-Pilot/tests/test_visual_workspace.py`
- `MNQ-Pilot/tests/test_orderflow_integrity.py`
- `docs/TRADINGAGENTS-SUPERVISOR.md`
- `docs/TRADINGAGENTS-ASSESSMENT.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

## Next evidence gates

Cohort remains **3 eligible distinct futures sessions / 87 labels / 12 more needed**.
Existing Sunday-Thursday capture reminders remain active; no redundant capture or
new account activation. Obtain longer qualified histories, preregister the
forecast-to-policy experiment, measure local specialist accuracy and debate/memory
benefit against simpler reviews, then evaluate unseen sessions and frozen shadow.
A local LLM installation alone does not complete self-improving strategy research.

Sources: [TradingAgents](https://github.com/TauricResearch/TradingAgents),
[official Ollama release](https://github.com/ollama/ollama/releases/tag/v0.40.3),
[Qwen model](https://ollama.com/library/qwen3.5),
[Ollama local configuration](https://docs.ollama.com/faq).

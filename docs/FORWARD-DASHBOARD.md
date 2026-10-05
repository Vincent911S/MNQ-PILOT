# Forward candidate heatmap

October 4, 2026 HST; user-approved read-only integration on
`codex/forward-paper-testing`. Astra Low is sufficient for this presentation
increment. The collector, strategies, sizing, risk gates and simulated execution
remain unchanged. No broker calls or credentials are used by the viewer.

The master desk now contains a separate forward panel above the recorded-frame
summary. It polls `/api/forward-paper` every five seconds; the collector produces
snapshots every thirty seconds. These are forward-run snapshots, not agent-frame
playback or the dashboard's separate legacy paper account. The selected run and
NY/extended experiment mode are explicit. Candidate accounts are not summed into
a purported portfolio result.

Each of eighteen candidate buttons displays net marked paper P&L: latest sampled
equity minus the frozen starting balance. Estimated costs are already included
by the collector. Green is positive, red negative, zero neutral. Missing/censored
values are unavailable, and snapshots older than ninety seconds are gray and
marked stale. A stopped run is labeled stopped; it cannot look like an active
stream. Closed net for a censored path is explicitly partial evidence.

Click a tile for parameters/identity, closed P&L, estimated open net, quantities,
entry, stop, targets, observed feature bars, hypothesis/decision counts and latest
decision reason. Bar counts are not claimed as proof of readiness. The adjacent
list shows recent completed simulated trades, their candidate, side, size,
entry, closing time and net result. No profit is fabricated while warming up.

The endpoint reads existing bounded JSON files only, whitelists display fields,
rejects traversal/unknown query fields, prefers FINAL over status and creates no
missing artifacts. Incomplete or invalid reports do not become zero-profit runs.
All raw files, snapshots and UI screenshots remain excluded from Git.

## Viewing without disturbing the collector

`MNQ-Pilot/View-Forward-Paper.cmd` starts `pilot.forward_dashboard` on
`http://127.0.0.1:18768/`. It serves the same dashboard in a separately created,
ignored viewer workspace, reads actual forward reports and rejects all POSTs.
Its other desk panels are empty separate viewer state. It cannot start/stop the
collector, change settings or enable entries. The normal application also gains
the panel after a normal server restart; no running trading process was restarted
for this work. Keep the collector console open for ongoing data collection.

The viewer is localhost-only. It is not a public/mobile hosting endpoint; use
the user's desktop remote access when viewing from another device. Mac users can
invoke `.venv-macos/bin/python -B -m pilot.forward_dashboard`; macOS was not tested.

## Observed state and verification

The earlier run `forward-paper-20261005T013644Z-f36ed1c5` had stopped updating at
15:38:55 HST; raw input ended around 15:39:17. There was no running collector and
no FINAL/STOPPED report when inspected. Preserve it as interrupted, not completed;
the cause is unconfirmed. Its last snapshot held 1,070 prints and no trades.

The user entered local credentials in the reopened launcher. New run
`forward-paper-20261005T014900Z-83943f50` was verified through the HTTP endpoint
and actual UI: recent snapshot, extended mode, eighteen candidates, 123 prints,
zero positions/closed trades at the check. This establishes display/receipt flow,
not completed forward acceptance or a trading edge. Earlier source-version
manifests remain unchanged; historical replay requires their matching code.

Windows verification: 749 Python tests passed, zero failed/errored/skipped.
Twenty distinct JavaScript tests passed, zero failures/skips. Includes new
projection/HTTP tests, stale/censored semantics, signed heatmap colors and
missing-value handling. Narrow-viewport UI was visually checked, and clicking a
candidate correctly switched the inspector. No macOS result is claimed.

Files added: pilot/forward_view.py, pilot/forward_dashboard.py,
dist/forward-panel.js, View-Forward-Paper.cmd, tests/test_forward_view.py,
tests/test_forward_panel.js (under MNQ-Pilot). Existing application files changed:
pilot/server.py (GET/static route only), dist/index.html, dist/style.css,
dist/app.js (viewer source label only). Architecture/roadmap/handoff and this
report document the change. No collector or trading logic changes.

# M2 empirical depth policy

September 25, 2026 HST. Branch: `codex/m2-order-flow-engine`.
Starting checkpoint: `ed98533`.

**M2 bounded empirical engine: COMPLETE WITH DOCUMENTED LIMITATIONS.**
The original verified-production-depth assurance goal remains deferred, not
certified by this result. This is the explicit empirical scope authorized by
the user, not a claim that unknown provider guarantees have been established.

The user explicitly authorized proceeding with best-supported assumptions and
revisiting them if later evidence disagrees. This changes the acceptance basis
for the bounded M2 observational engine. Provider clarification is no longer a
development prerequisite. It does **not** establish a verified full exchange
book, authorize strategy use, or silently satisfy the original production-depth
assurance requirement. M1 acceptance is unchanged. M3 has not started.

## Assumptions and their limits

| Rule used | Supporting evidence and limitation |
| --- | --- |
| Side-event `volume` is the absolute displayed quantity at that price. | It matches the preserved same-stream comparisons substantially better than additive volume or `currentVolume`. It is an empirical protocol interpretation. |
| Zero quantity deletes a level; deletion of an absent level is harmless. | Hundreds of absent-level zeros occur in valid captures. They are counted, not treated as invented negative liquidity. |
| Reset clears the candidate book. Reconnect starts a new adapter and identity. | Both controlled connections began with Reset/startup observations. A new connection must warm independently; previous quantities are never carried across. |
| Best-price notifications are diagnostic, separate from level mutations. | The five observed disagreements resolved at the next same-side best notification about 42–52 milliseconds later. This supports asynchronous categories, not proof of atomic ordering or which quantity is exchange-authoritative. |
| A two-second post-ack observation window, five observed levels per side and fresh side updates permit empirical measurements. | These are conservative, configurable research eligibility rules, **not** a snapshot-completion detector. Quiet markets can remain unavailable. |

Apply local receipt order. Do not sort cross-category event timestamps, overwrite
the ladder with best notifications, subtract guessed executions, or erase
discrepancy counters. A local sequence cannot detect messages dropped upstream
of the receiver. The observed top-N is not a guaranteed complete top-N from the
exchange: missed/out-of-scope changes remain possible under these assumptions.

The 8,987-observation capture contains 3,098 post-ack ask and 3,192 post-ack
bid side updates. Maximum event-to-receipt delay is 0.480 seconds; maximum
same-side receipt gap is 0.846 seconds. The 7,755-observation recovery capture
contains 2,857 ask and 2,757 bid side updates, maximum delay 0.082 seconds and
maximum same-side gap 0.451 seconds. These support exercising the default
freshness policy on these inputs, not a guarantee about longer/quieter sessions.

## Output and recovery contract

Empirical outputs carry their policy/configuration and identity, explicitly
distinguish empirical readiness from verified capabilities, and do not authorize
trading. Strict verified-capability calculations remain the default. Shared
arithmetic prevents separate empirical and strict formulas from drifting.

Both sides must refresh after acknowledgement in the current generation;
sentinel/startup timestamps do not count as fresh side observations. Fresh trade,
best-price or other messages cannot keep an old side fresh. Invalid input, local
gaps, stale sides and disconnects require explicit recovery; a later isolated
update does not repair continuity. Reset restarts observation warmup. Recovery
never upgrades the evidence to provider-verified.

No strategy, risk, order, Market calculation, dashboard, broker execution or
runtime database behavior is changed. This engine is reusable through serialized
event application and offline capture replay. Existing production depth
integration remains separate from this empirical engine acceptance.

## Use and interpretation

From `MNQ-Pilot/`, the offline command is:

```text
python -B -m pilot.depth_capture_replay --capture <preserved-capture.jsonl> --empirical
```

Use the platform's project virtual environment. Omit `--empirical` to retain
strict behavior. The report keeps strict `book_metrics` separate from
`empirical_book_metrics` and `empirical_evidence`. Overall `ready` remains false
for production. Empirical `eligible`/`ready` describes only the historical
observation at its evaluation time, not current market availability.

`EmpiricalDepthObserver.apply(payload, envelope, phase)` is the same serialized
event boundary for a future read-only live consumer and for replay. A live
consumer must call `check_staleness(as_of)` while idle, call `disconnect()` when
the connection closes, and use a new observer for a new connection. It must not
read `ready` without the accompanying evidence/policy fields. Existing trading
and dashboard paths do not consume this API automatically.

## Preserved-capture verification

Both preserved captures replayed without changing their bytes. Strict adapter
views and strict metrics were identical with and without empirical mode.
Strict metric values remained unavailable; all five empirical metrics were
eligible at the final historical observation. Discrepancy counters were preserved.

| Capture | Observations | Warming / empirically ready observations | First eligible receipt | Final spread | Final L1 / observed-five-level imbalance |
| --- | ---: | ---: | ---: | --- | --- |
| `depth-api-20260922T115953Z-ce639a53.jsonl` | 8,987 | 1,396 / 7,591 | 1,397 | 0.50 points / 2 ticks | -0.142857 / -0.066667 |
| `depth-recovery-20260924T005414Z-c4944c42-second.jsonl` | 7,755 | 885 / 6,870 | 886 | 0.50 points / 2 ticks | -0.400000 / -0.196078 |

The first capture retains one price and two quantity discrepancies; the
recovered connection retains two quantity discrepancies. No malformed inputs
or local receipt discontinuities occurred. These are historical replay results,
not a new authenticated live session or independent full-book verification.
The intentionally interrupted first recovery capture is still rejected by the
normal completed-capture replay path; no evidence was rewritten to make it pass.

Unchanged SHA-256 hashes:

- Initial capture: `88fa8f3a3004d4ab31c08a1b05b0624bac3fc7ce773fddad1334f5136c2dc317`.
- Recovered connection: `a111e80261dddcf5d380083ca1c209ad12434289f22c3bc66cd1057ed650218f`.

## Follow-up boundaries

Provider clarification would improve assurance and remains useful. The prepared
question packet is optional; no message has been sent. Future production use must
review missing sequence/snapshot guarantees and independent feed/DOM evidence.
Longer captures across sessions, contract rolls and recovery conditions can
challenge these assumptions without rewriting preserved evidence.

Do not turn absorption, exhaustion or pulling/stacking research definitions into
trading signals as part of this change. Preserve their existing definitions and
the separation of observed trade flow from depth category 5.

## Tests, review and checkpoint

Full network-guarded offline suite on Windows Python 3.12.10:
**464 passed / 0 failed / 0 errored / 0 skipped**, 13.172 seconds.
Fifteen tests were added over the 449-test baseline. They cover empirical
eligibility, warmup, one-sided/delayed/sentinel data, idle and per-side freshness,
reset/gap/epoch/reconnect handling, locked books, foreign/malformed inputs,
atomic rejection of invalid epoch timing, strict-mode preservation and replay.
Review caught and corrected foreign-input freshness poisoning, malformed-envelope
handling, sentinel freshness inheritance, and validating epoch time after mutation.
The first sandboxed test attempt was blocked by Windows temporary-directory
permissions; the normal-permission offline run above completed successfully.

The only arithmetic change extracts existing book formulas into a shared helper.
Trade-flow accumulation and all production strategy/risk/order code are unchanged.
No authenticated session was launched, runtime database changed, or backup removed.
Captures, logs, runtime data and credentials remain ignored and unpublished.
Implementation commit: `f869e9c19c246c57be7bbddc54ee881e410d0a3e`.
[CI run 36126131778](https://github.com/Vincent911S/MNQ-PILOT/actions/runs/36126131778)
passed all four Windows/macOS Python 3.11/3.12 jobs, each **464 passed / 0 failed /
0 errored / 0 skipped**. Authenticated macOS remains untested. The implementation
is pushed to the private origin branch; this final evidence-only documentation
checkpoint follows it. No merges, history rewrites or runtime-data publication.

Exact files changed in this checkpoint:

- `AGENTS.md`
- `MNQ-Pilot/pilot/empirical_depth.py`
- `MNQ-Pilot/pilot/order_flow.py`
- `MNQ-Pilot/pilot/depth_capture_replay.py`
- `MNQ-Pilot/tests/test_empirical_depth.py`
- `MNQ-Pilot/tests/test_order_flow.py`
- `MNQ-Pilot/tests/test_depth_capture_replay.py`
- `docs/M2-EMPIRICAL-POLICY.md`
- `docs/M2-ORDER-FLOW-ENGINE.md`
- `docs/M2-PROVIDER-QUESTIONS.md`
- `docs/CURRENT_ARCHITECTURE.md`
- `docs/MIGRATION_ROADMAP.md`
- `docs/SESSION-HANDOFF.md`

Recommended next phase: **M3 typed agent interfaces around shared calculations**,
preserving empirical evidence labels and diagnostic-only depth use. Astra Medium
is recommended for the cross-boundary interface design; scoped implementation
can use Sol. Do not begin M3 until the user authorizes it.

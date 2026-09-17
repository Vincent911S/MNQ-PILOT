# Synthetic replay golden fixture

`replay-golden.json` was characterized using `pilot/server.py` from commit
`6d1a7b2bc7a2bbac0c5819441d3f883c44ba684a`, before replay-bundle instrumentation.
It contains no runtime market data or credentials. The input generator is
`test_replay_bundle.BundleTests.test_real_signals_fills_and_rejections_match_golden`,
using the pre-existing synthetic scalp pullback fixture and arming at minute 13.

The normalized outcome includes market features, typed readiness, account,
position/pending state, full decision contents and trade economics. Only allocated
UUID fields (`id`, `decision_id`) and source labels are removed. In returned
decision order, statuses were blocked, filled, blocked, blocked; one completed
synthetic trade netted 102.0. This is a regression fixture, not performance evidence.
Do not regenerate the digest merely to make a changed strategy pass.

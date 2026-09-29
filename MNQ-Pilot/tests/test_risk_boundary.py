from dataclasses import FrozenInstanceError, replace
from datetime import timedelta
import unittest

from pilot.agent_contracts import EvaluationContext, config_digest, freeze
from pilot.agent_interfaces import ContinuationStrategyAgent, capture_market_frame
from pilot.decision import DecisionEngine
from pilot.domain import Config, Signal, plan_trade_checked as compatibility_plan
from pilot.engine import Engine
from pilot.market_data import TradeEvent
from pilot.paper_execution import PaperExecutionMixin
from pilot.risk import (
    AccountSnapshot, entry_block, evaluate_shadow_risk, plan_trade_checked,
)
from pilot.scalps import scalp_signals
from pilot.sessions import paper_config
from test_agent_interfaces import NOW, market_for
from test_core import BASE, signal
from test_scalps import market as scalp_market


def snapshot(cfg, **changes):
    values = dict(
        account_id='paper-test', mode='paper', captured_at=NOW,
        expires_at=NOW + timedelta(seconds=5), balance=0, floor=-2000,
        day_net=0, day_count=0, loss_count=0, day_locked=False,
        position_open=False, pending_entry=False, armed=True,
        data_paused=False, halt=None, last_entry_time=None,
        config_digest=config_digest(cfg),
    )
    values.update(changes)
    return AccountSnapshot(**values)


def integrated_record(cfg, side=1, quality_rejection=None):
    market = market_for(side)
    market.cfg = cfg
    event = TradeEvent('MNQZ6', 'risk-c', 10, NOW, NOW,
                       market.last.price, market.last.volume, market.last.side)
    context = EvaluationContext.for_event(
        event, cfg, epoch_id='risk-e', evaluated_at=NOW,
        expires_at=NOW + timedelta(seconds=cfg.stale_seconds),
        input_basis='observed_trades', config_version='config-v1',
        code_version='m5-tests')
    frame = capture_market_frame(market, event, context)
    evaluation = ContinuationStrategyAgent().evaluate(frame)
    if quality_rejection is not None:
        changed_signal = replace(
            evaluation.candidate.signal,
            setup_context=freeze({'quality_rejection': quality_rejection}),
        )
        evaluation = replace(
            evaluation,
            candidate=replace(evaluation.candidate, signal=changed_signal),
        )
    return DecisionEngine().evaluate(
        context, (evaluation,), evaluated_at=NOW), evaluation


class PlannerExtractionTests(unittest.TestCase):
    def test_continuation_long_short_goldens_and_compatibility_wrapper(self):
        cfg = Config(base_trade_risk=200)
        expected = {
            1: (8, 188.0, [23025.0, 23070.0, 23100.0, 23130.0, 23160.0]),
            -1: (8, 188.0, [22975.0, 22930.0, 22900.0, 22870.0, 22840.0]),
        }
        for side, golden in expected.items():
            with self.subTest(side=side):
                direct = plan_trade_checked(signal(side), cfg, 0, -2000, 0)
                self.assertEqual(direct, compatibility_plan(signal(side), cfg, 0, -2000, 0))
                plan, reason = direct
                self.assertEqual(reason, 'Accepted: continuation limit entry')
                self.assertEqual(
                    (plan['quantity'], plan['risk'], [target['price'] for target in plan['targets']]),
                    golden)

    def test_rejection_and_scalp_goldens(self):
        rejected = signal()
        rejected.levels = []
        plan, reason = plan_trade_checked(rejected, Config(), 0, -2000, 0)
        self.assertIsNone(plan)
        self.assertEqual(
            reason,
            'No structural runner level beyond TP1 at 23050.00 ($400 position gross)')

        market = scalp_market()
        scalp = scalp_signals(market, market.cfg)[0]
        plan, reason = plan_trade_checked(scalp, market.cfg, 0, -2000, 0)
        self.assertEqual(reason, 'Accepted: next-print scalp entry')
        self.assertEqual(
            (plan['quantity'], plan['risk'], plan['entry'], plan['stop'],
             plan['targets'][0]['price'], plan['entry_type']),
            (3, 49.5, 23111.0, 23104.5, 23122.5, 'next_print'))


class EntryBoundaryTests(unittest.TestCase):
    def test_gate_precedence_is_exact(self):
        cfg = Config(entry_end='15:00')
        base = snapshot(cfg)
        cases = (
            (dict(halt='halted', data_paused=True, armed=False), 'halted'),
            (dict(data_paused=True, armed=False), 'Waiting for a stable fresh data feed'),
            (dict(armed=False, day_net=1000), 'Entries paused by user'),
            (dict(day_net=cfg.winning_day_net, day_count=99), 'Winning-day target reached; new entries stopped'),
            (dict(day_count=cfg.max_trades_per_day, loss_count=99), 'Maximum trades per day reached'),
            (dict(loss_count=cfg.max_losing_trades, day_locked=True), 'Maximum losing trades reached'),
            (dict(day_locked=True, position_open=True), 'Daily or account risk lock'),
            (dict(position_open=True, pending_entry=True), 'Another position is open'),
            (dict(pending_entry=True, last_entry_time=NOW), 'Another entry is pending'),
            (dict(last_entry_time=NOW), '60-second entry cooldown'),
        )
        self.assertIsNone(entry_block(base, cfg, NOW))
        for changes, expected in cases:
            with self.subTest(expected=expected):
                self.assertEqual(entry_block(replace(base, **changes), cfg, NOW), expected)

    def test_engine_uses_shared_gate_and_paper_mixin(self):
        self.assertTrue(issubclass(Engine, PaperExecutionMixin))
        self.assertNotIn('fill_entry', Engine.__dict__)
        cfg = Config(entry_end='15:00')
        account = snapshot(cfg, loss_count=cfg.max_losing_trades)
        self.assertEqual(entry_block(account, cfg, NOW), 'Maximum losing trades reached')


class AccountSnapshotTests(unittest.TestCase):
    def test_snapshot_is_validated_stable_and_immutable(self):
        cfg = Config()
        account = snapshot(cfg)
        self.assertEqual(account.snapshot_id, snapshot(cfg).snapshot_id)
        with self.assertRaises(FrozenInstanceError):
            account.balance = 1
        with self.assertRaisesRegex(ValueError, 'finite'):
            snapshot(cfg, balance=float('nan'))
        with self.assertRaisesRegex(ValueError, 'mode'):
            snapshot(cfg, mode='research')
        with self.assertRaisesRegex(ValueError, 'after captured'):
            snapshot(cfg, expires_at=NOW)


class ShadowRiskTests(unittest.TestCase):
    def test_m3_m4_record_integrates_with_frozen_shadow_plan(self):
        cfg = Config(entry_end='15:00', tp1_position_gross=5)
        record, evaluation = integrated_record(cfg)
        result = evaluate_shadow_risk(record, cfg, snapshot(cfg), NOW)
        self.assertTrue(result.approved)
        self.assertTrue(result.risk_approved)
        self.assertFalse(result.execution_authorized)
        self.assertEqual(result.decision_id, record.decision_id)
        self.assertEqual(result.candidate_id, evaluation.candidate.candidate_id)
        self.assertEqual(result.account_snapshot_id, snapshot(cfg).snapshot_id)
        self.assertEqual(result.config_digest, config_digest(cfg))
        self.assertEqual(result.plan['quantity'], 10)
        with self.assertRaises(TypeError):
            result.plan['targets'][0]['filled'] = 1

    def test_result_expiry_is_capped_and_approved_constructor_is_fail_closed(self):
        cfg = Config(entry_end='15:00', tp1_position_gross=5)
        record, _ = integrated_record(cfg)
        account = snapshot(
            cfg, captured_at=NOW-timedelta(seconds=5),
            expires_at=NOW+timedelta(seconds=60))
        result = evaluate_shadow_risk(record, cfg, account, NOW)
        self.assertTrue(result.approved)
        self.assertEqual(result.expires_at, NOW+timedelta(seconds=5))
        with self.assertRaisesRegex(ValueError, 'remain fresh'):
            replace(result, evaluated_at=result.expires_at)
        with self.assertRaisesRegex(ValueError, 'Practice'):
            replace(result, mode='practice')

    def test_expired_account_and_mixed_configuration_fail_closed(self):
        cfg = Config(entry_end='15:00', tp1_position_gross=5)
        record, _ = integrated_record(cfg)
        expired = evaluate_shadow_risk(
            record, cfg, snapshot(cfg, captured_at=NOW-timedelta(seconds=5), expires_at=NOW), NOW)
        self.assertEqual(expired.reasons, ('ACCOUNT_SNAPSHOT_EXPIRED',))
        self.assertFalse(expired.approved)

        other = Config(entry_end='14:59', tp1_position_gross=5)
        mixed = evaluate_shadow_risk(record, other, snapshot(other), NOW)
        self.assertEqual(mixed.reasons, ('CONFIG_DIGEST_MISMATCH',))
        self.assertFalse(mixed.approved)

        stale = evaluate_shadow_risk(
            record, cfg, snapshot(cfg, captured_at=record.expires_at-timedelta(seconds=1),
                                  expires_at=record.expires_at+timedelta(seconds=1)),
            record.expires_at)
        self.assertEqual(stale.reasons, ('DECISION_NOT_USABLE_OR_FRESH',))

        overlong = snapshot(
            cfg, captured_at=NOW-timedelta(seconds=5),
            expires_at=NOW+timedelta(seconds=60))
        capped_stale = evaluate_shadow_risk(
            record, cfg, overlong, NOW+timedelta(seconds=5))
        self.assertEqual(capped_stale.reasons, ('ACCOUNT_SNAPSHOT_EXPIRED',))

    def test_invalid_config_and_source_quality_rejection_fail_closed(self):
        cfg = Config(entry_end='15:00', tp1_position_gross=5)
        record, _ = integrated_record(cfg)
        invalid = Config(entry_end='15:00', tp1_position_gross=5, max_trade_risk=201)
        with self.assertRaisesRegex(ValueError, 'Risk must satisfy'):
            evaluate_shadow_risk(record, invalid, snapshot(invalid), NOW)

        quality_record, _ = integrated_record(cfg, quality_rejection='fixture veto')
        quality = evaluate_shadow_risk(quality_record, cfg, snapshot(cfg), NOW)
        self.assertFalse(quality.approved)
        self.assertIsNone(quality.plan)
        self.assertEqual(quality.reasons, ('Quality filter: fixture veto',))

    def test_research_mode_requires_real_all_session_paper_config(self):
        cfg = Config(entry_end='15:00', tp1_position_gross=5)
        record, _ = integrated_record(cfg)
        rejected = evaluate_shadow_risk(
            record, cfg, snapshot(cfg, mode='independent_trials'), NOW)
        self.assertEqual(
            rejected.reasons,
            ('INDEPENDENT_TRIALS_REQUIRES_ALL_SESSION_PAPER_CONFIG',))

        research_cfg = paper_config(
            Config(entry_end='15:00', tp1_position_gross=5), 'all', 'continuation')
        research_record, _ = integrated_record(research_cfg)
        isolated = snapshot(
            research_cfg, mode='independent_trials', balance=-10000, floor=9999,
            day_net=-9999, day_count=99, loss_count=99, day_locked=True,
            last_entry_time=NOW)
        result = evaluate_shadow_risk(research_record, research_cfg, isolated, NOW)
        self.assertTrue(result.approved)
        self.assertEqual(result.plan['quantity'], 10)

    def test_shadow_risk_never_approves_practice_mode(self):
        cfg = Config(entry_end='15:00', tp1_position_gross=5)
        record, _ = integrated_record(cfg)
        result = evaluate_shadow_risk(record, cfg, snapshot(cfg, mode='practice'), NOW)
        self.assertFalse(result.approved)
        self.assertFalse(result.execution_authorized)
        self.assertEqual(result.reasons, ('PRACTICE_MODE_NOT_ALLOWED_FOR_SHADOW_RISK',))


if __name__ == '__main__':
    unittest.main()

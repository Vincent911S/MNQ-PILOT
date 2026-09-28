from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone
import unittest

from pilot.agent_contracts import (
    AgentObservation, StrategyEvaluation, EvaluationContext, FrozenBar, FrozenMap, FrozenSignal,
    config_digest, stable_json,
)
from pilot.domain import Config, Signal
from pilot.market_data import TradeEvent
from pilot.readiness import Status


NOW = datetime(2026, 9, 28, 18, tzinfo=timezone.utc)


def event(sequence=1):
    return TradeEvent('MNQZ6', 'trade-connection', sequence, NOW, NOW,
                      23000.0, 2, 1)


class AgentContractTests(unittest.TestCase):
    def test_result_reasons_cannot_smuggle_mutable_values(self):
        context = EvaluationContext.for_event(
            event(), Config(), epoch_id='e', evaluated_at=NOW, expires_at=NOW,
            input_basis='observed_trades', config_version='1', code_version='1')
        for reasons in ([{'mutable': []}], ['']):
            with self.assertRaisesRegex(ValueError, 'nonempty strings'):
                AgentObservation('id', 'agent', Status.UNAVAILABLE, reasons,
                                 context, NOW, ())
            with self.assertRaisesRegex(ValueError, 'nonempty strings'):
                StrategyEvaluation('id', 'agent', Status.UNAVAILABLE, reasons,
                                   context, NOW, None, {})

    def test_context_binds_concrete_config_and_caps_freshness(self):
        cfg = Config()
        ctx = EvaluationContext.for_event(
            event(), cfg, epoch_id='trade-epoch', evaluated_at=NOW,
            expires_at=NOW + timedelta(seconds=cfg.stale_seconds),
            input_basis='observed_trades', config_version='config-v1',
            code_version='source-v1',
        )
        self.assertEqual(ctx.config_digest, config_digest(cfg))
        self.assertTrue(ctx.fresh)
        self.assertFalse(ctx.reevaluate(ctx.expires_at + timedelta(microseconds=1)).fresh)
        with self.assertRaisesRegex(ValueError, 'freshness bound'):
            EvaluationContext.for_event(
                event(), cfg, epoch_id='trade-epoch', evaluated_at=NOW,
                expires_at=NOW + timedelta(seconds=cfg.stale_seconds + 1),
                input_basis='observed_trades', config_version='config-v1',
                code_version='source-v1',
            )
        with self.assertRaisesRegex(ValueError, 'precede'):
            ctx.reevaluate(NOW - timedelta(microseconds=1))

    def test_context_rejects_naive_future_and_invalid_digest(self):
        values = dict(
            provider='projectx', contract_id='MNQZ6', connection_id='c', epoch_id='e',
            receipt_watermark=1, provider_watermark=None, event_time=NOW,
            received_at=NOW, evaluated_at=NOW, expires_at=NOW,
            input_basis='observed_trades', config_type='pilot.domain.Config',
            config_version='1', config_digest='0' * 64, code_version='source-v1',
            schema_version=1, calculation_version='agent-interfaces-v1',
        )
        with self.assertRaisesRegex(ValueError, 'aware'):
            EvaluationContext(**{**values, 'event_time': NOW.replace(tzinfo=None)})
        with self.assertRaisesRegex(ValueError, 'future'):
            EvaluationContext(**{**values, 'received_at': NOW + timedelta(seconds=1)})
        with self.assertRaisesRegex(ValueError, 'SHA-256'):
            EvaluationContext(**{**values, 'config_digest': 'not-a-digest'})

    def test_frozen_map_defensively_copies_nested_mutable_values(self):
        original = {'nested': {'items': [1, 2]}}
        frozen = FrozenMap((('root', original),))
        original['nested']['items'].append(3)
        self.assertEqual(frozen['root']['nested']['items'], (1, 2))
        with self.assertRaises((FrozenInstanceError, AttributeError, TypeError)):
            frozen.entries = ()
        with self.assertRaises(TypeError):
            frozen['root']['nested']['items'][0] = 9
        self.assertEqual(stable_json(frozen), stable_json(FrozenMap((('root', {'nested': {'items': [1, 2]}}),))))

    def test_frozen_signal_round_trips_every_legacy_field(self):
        setup = {'profile': 'baseline', 'nested': {'values': [1, 2]}}
        signal = Signal('VWAP continuation', 1, 23000.0, 22995.0, .72,
                        [1.0, 2.0], [23010.0], 'reason', NOW.isoformat(),
                        kind='continuation', target=23010.0, max_hold_seconds=0,
                        setup_context=setup)
        frozen = FrozenSignal.from_signal(signal)
        setup['nested']['values'].append(3)
        self.assertEqual(frozen.to_dict(), {
            'strategy': 'VWAP continuation', 'side': 1, 'entry': 23000.0,
            'stop': 22995.0, 'score': .72, 'features': [1.0, 2.0],
            'levels': [23010.0], 'reason': 'reason', 'timestamp': NOW.isoformat(),
            'kind': 'continuation', 'target': 23010.0, 'max_hold_seconds': 0,
            'setup_context': {'nested': {'values': [1, 2]}, 'profile': 'baseline'},
        })
        with self.assertRaises((FrozenInstanceError, AttributeError)):
            frozen.features = ()

    def test_direct_contract_constructors_reject_malformed_numeric_schema(self):
        with self.assertRaises(ValueError):
            FrozenBar(NOW.isoformat(), float('nan'), 2, 0, 1, 1, 0, 0)
        with self.assertRaises(ValueError):
            FrozenBar(NOW.isoformat(), 1, 2, 0, 1, 1, 0, 2)
        with self.assertRaises(ValueError):
            FrozenSignal('x', True, 1, 1, .7, (), (), 'r', NOW.isoformat(),
                         'continuation', None, 0, FrozenMap(()))
        with self.assertRaises(ValueError):
            FrozenMap((('mutable', object()),))


if __name__ == '__main__':
    unittest.main()

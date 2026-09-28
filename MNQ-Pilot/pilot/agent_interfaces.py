"""Deterministic opt-in interfaces over existing market and M2 calculations."""
from __future__ import annotations

from dataclasses import fields
from datetime import timedelta
from decimal import Decimal
import math

from .agent_contracts import (
    AgentObservation,
    CandidateSignal,
    EvaluationContext,
    FeatureObservation,
    FrozenBar,
    FrozenMap,
    FrozenSignal,
    MarketFrame,
    StrategyEvaluation,
    config_digest,
    config_type_name,
    freeze,
    stable_id,
)
from .empirical_depth import EmpiricalDepthView
from .domain import stamp
from .market import Market
from .market_data import TradeEvent
from .order_flow import (
    CALCULATION_VERSION as ORDER_FLOW_CALCULATION_VERSION,
    SCHEMA_VERSION as ORDER_FLOW_SCHEMA_VERSION,
    BookOrderFlowMetrics, OrderFlowMetric, TradeFlowSnapshot,
)
from .readiness import Status
from .scalps import ema


def _same_number(left, right) -> bool:
    return (not isinstance(left, bool) and not isinstance(right, bool) and
            isinstance(left, (int, float, Decimal)) and
            isinstance(right, (int, float, Decimal)) and left == right)


def _status(value) -> Status:
    try:
        return value if isinstance(value, Status) else Status(value)
    except ValueError:
        raise ValueError(f'unsupported readiness status: {value!r}') from None


def _readiness(frame: MarketFrame, name: str) -> tuple[Status, tuple[str, ...], str]:
    features = frame.readiness['features']
    record = features[name]
    return (_status(record['status']), tuple(record['reasons']), record['basis'])


def _feature(frame: MarketFrame, name: str, value, units: str, *, readiness: str,
             basis: str | None = None) -> FeatureObservation:
    status, reasons, readiness_basis = _readiness(frame, readiness)
    if status is Status.READY and value is None:
        status, reasons = Status.UNAVAILABLE, ('FEATURE_VALUE_UNAVAILABLE',)
    provenance = readiness_basis if basis is None else f'{readiness_basis}; calculation={basis}'
    return FeatureObservation(
        name, status, value if status is Status.READY else None, units, reasons,
        provenance,
    )


def _overall(features: tuple[FeatureObservation, ...]) -> tuple[Status, tuple[str, ...]]:
    if any(item.status is Status.READY for item in features):
        return Status.READY, ()
    for status in (Status.INVALID, Status.STALE, Status.WARMING, Status.UNAVAILABLE):
        matching = [item for item in features if item.status is status]
        if matching:
            reasons = tuple(dict.fromkeys(reason for item in matching for reason in item.reasons))
            return status, reasons
    return Status.UNAVAILABLE, ('NO_FEATURES',)


def _expired_features(features: tuple[FeatureObservation, ...], reason: str) -> tuple[FeatureObservation, ...]:
    return tuple(FeatureObservation(item.name, Status.STALE, None, item.units,
                                    (reason,), item.basis) for item in features)


def _evaluation_context(frame: MarketFrame, as_of) -> EvaluationContext:
    return frame.context if as_of is None else frame.context.reevaluate(as_of)


def capture_market_frame(
    market: Market,
    event: TradeEvent,
    context: EvaluationContext,
    *,
    calendar=None,
    paused: bool = False,
) -> MarketFrame:
    """Copy one coherent market frame while the caller owns Market serialization.

    This function intentionally performs no locking.  The existing Market owner
    must serialize capture with updates, just as it serializes ``Market.update``.
    """
    if not isinstance(market, Market):
        raise ValueError('market must be a Market')
    if not isinstance(event, TradeEvent):
        raise ValueError('event must be a TradeEvent')
    if not isinstance(context, EvaluationContext):
        raise ValueError('context must be an EvaluationContext')
    if context.config_type != config_type_name(market.cfg):
        raise ValueError('context configuration type does not match Market.cfg')
    if context.config_digest != config_digest(market.cfg):
        raise ValueError('context configuration digest does not match Market.cfg')
    maximum_expiry = min(event.timestamp, event.received_at) + timedelta(
        seconds=market.cfg.stale_seconds)
    if context.expires_at > maximum_expiry:
        raise ValueError('context expiry exceeds the configured market freshness bound')
    expected_identity = (
        event.provider, event.contract_id, event.connection_id, event.sequence,
        event.timestamp, event.received_at,
    )
    actual_identity = (
        context.provider, context.contract_id, context.connection_id,
        context.receipt_watermark, context.event_time, context.received_at,
    )
    if actual_identity != expected_identity:
        raise ValueError('event identity or watermark does not match evaluation context')
    last = market.last
    if last is None or not (
        last.timestamp == event.timestamp and
        _same_number(last.price, event.price) and
        _same_number(last.volume, event.volume) and
        _same_number(last.side, event.side)
    ):
        raise ValueError('supplied TradeEvent does not match Market.last')

    # All reads and the legacy signal evaluation occur before this immutable frame
    # is returned.  No Market, config, bar, signal-list, or dict reference escapes.
    bars = tuple(FrozenBar(
        bar.timestamp, bar.open, bar.high, bar.low, bar.close,
        bar.volume, bar.delta, bar.classified,
    ) for bar in tuple(market.bars))
    if any(stamp(left.timestamp) >= stamp(right.timestamp)
           for left, right in zip(bars, bars[1:])):
        raise ValueError('closed bars must have unique ascending timestamps')
    if any(stamp(bar.timestamp) + timedelta(minutes=1)
           > event.timestamp for bar in bars):
        raise ValueError('market frame contains a future or unclosed bar')
    atr = market.atr
    vwap = market.vwap
    vwap_samples = tuple(market.vwaps)
    decision_vwap = vwap_samples[-1] if vwap_samples else None
    area_value = market.value_area()
    area = freeze(area_value) if area_value is not None else None
    if area is not None and not isinstance(area, FrozenMap):
        raise ValueError('value area must be a mapping')
    historical = freeze(market.historical_levels)
    if not isinstance(historical, FrozenMap):
        raise ValueError('historical levels must be a mapping')
    readiness = freeze(market.feature_readiness(
        as_of=context.evaluated_at, calendar=calendar, paused=paused,
    ))
    if not isinstance(readiness, FrozenMap):
        raise ValueError('feature readiness must be a mapping')
    signal = market.signal(market.cfg)
    frozen_signal = FrozenSignal.from_signal(signal) if signal is not None else None
    anchor = market.anchor
    basis = market.vwap_basis
    if context.input_basis == 'ohlc_approximation':
        basis = ('one-minute OHLCV HLC3 × volume approximation; completed bars only; '
                 'exchange trade prints unavailable')

    frame_values = {
        'context': context,
        'event': event,
        'bars': bars,
        'atr': atr,
        'vwap': vwap,
        'decision_vwap': decision_vwap,
        'vwap_samples': vwap_samples,
        'vwap_basis': basis,
        'vwap_anchor': anchor,
        'value_area': area,
        'historical_levels': historical,
        'readiness': readiness,
        'signal': frozen_signal,
    }
    return MarketFrame(stable_id('market-frame', frame_values), **frame_values)


class TechnicalAgent:
    name = 'technical-agent-v1'

    def evaluate(self, frame: MarketFrame, *, as_of=None) -> AgentObservation:
        if not isinstance(frame, MarketFrame):
            raise ValueError('frame must be a MarketFrame')
        context = _evaluation_context(frame, as_of)
        closes = [bar.close for bar in frame.bars]
        ema5 = ema(closes, 5)[-1] if closes else None
        ema9 = ema(closes, 9)[-1] if closes else None
        features = (
            _feature(frame, 'atr', frame.atr, 'points', readiness='atr'),
            _feature(frame, 'session_vwap', frame.vwap, 'points', readiness='session_vwap',
                     basis=frame.vwap_basis),
            _feature(frame, 'completed_bar_vwap_sample', frame.decision_vwap, 'points',
                     readiness='vwap_slope', basis='completed_bar_decision_sample'),
            _feature(frame, 'ema5', ema5, 'points', readiness='ema5',
                     basis='shared_scalps.ema_over_closed_bars'),
            _feature(frame, 'ema9', ema9, 'points', readiness='ema9',
                     basis='shared_scalps.ema_over_closed_bars'),
            _feature(frame, 'current_value_area', frame.value_area, 'price_levels',
                     readiness='current_profile', basis='Market.value_area'),
        ) + self._historical(frame)
        status, reasons = _overall(features)
        if not context.fresh:
            status, reasons = Status.STALE, ('CONTEXT_EXPIRED',)
            features = _expired_features(features, 'CONTEXT_EXPIRED')
        payload = FrozenMap((('readiness', frame.readiness),))
        values = {
            'agent': self.name, 'context': context, 'frame_id': frame.frame_id,
            'status': status, 'reasons': reasons, 'features': features,
        }
        return AgentObservation(stable_id('agent-observation', values), self.name,
                                status, reasons, context, frame.context.expires_at,
                                features, payload)

    @staticmethod
    def _historical(frame: MarketFrame) -> tuple[FeatureObservation, ...]:
        result = []
        for group in ('previous_day', 'previous_week'):
            record = frame.historical_levels.get(group)
            levels = record.get('levels') if isinstance(record, FrozenMap) else None
            for level in ('poc', 'vah', 'val'):
                name = f'{group}_{level}'
                value = levels.get(level) if isinstance(levels, FrozenMap) else None
                result.append(_feature(
                    frame, name, value, 'points', readiness=name,
                    basis='Market.historical_levels',
                ))
        record = frame.historical_levels.get('week_to_date')
        levels = record.get('levels') if isinstance(record, FrozenMap) else None
        result.append(_feature(
            frame, 'week_to_date_profile', levels, 'price_levels',
            readiness='week_to_date_profile', basis='Market.historical_levels',
        ))
        return tuple(result)


class RegimeAgent:
    name = 'regime-agent-v1'

    def evaluate(self, frame: MarketFrame, *, as_of=None) -> AgentObservation:
        if not isinstance(frame, MarketFrame):
            raise ValueError('frame must be a MarketFrame')
        context = _evaluation_context(frame, as_of)
        features = (
            _feature(frame, 'atr_context', frame.atr, 'points', readiness='atr'),
            _feature(frame, 'session_vwap_context', frame.vwap, 'points',
                     readiness='session_vwap', basis=frame.vwap_basis),
            FeatureObservation('regime_classification', Status.UNAVAILABLE, None,
                               'label', ('REGIME_CLASSIFIER_NOT_APPROVED',),
                               'no_approved_classifier'),
        )
        status, reasons = _overall(features)
        if not context.fresh:
            status, reasons = Status.STALE, ('CONTEXT_EXPIRED',)
            features = _expired_features(features, 'CONTEXT_EXPIRED')
        payload = FrozenMap((
            ('vwap_anchor', freeze(frame.vwap_anchor)),
            ('vwap_basis', frame.vwap_basis),
            ('classification_available', False),
        ))
        values = {'agent': self.name, 'context': context,
                  'frame_id': frame.frame_id, 'features': features}
        return AgentObservation(stable_id('agent-observation', values), self.name,
                                status, reasons, context, frame.context.expires_at,
                                features, payload)


class ContinuationStrategyAgent:
    name = 'continuation-strategy-agent-v1'

    def evaluate(self, frame: MarketFrame, *, as_of=None) -> StrategyEvaluation:
        if not isinstance(frame, MarketFrame):
            raise ValueError('frame must be a MarketFrame')
        context = _evaluation_context(frame, as_of)
        readiness = frame.readiness
        base = {'agent': self.name, 'context': context, 'frame_id': frame.frame_id,
                'signal': frame.signal}
        observation_id = stable_id('strategy-observation', base)
        if not context.fresh:
            return StrategyEvaluation(
                observation_id, self.name, Status.STALE, ('CONTEXT_EXPIRED',),
                context, frame.context.expires_at, None, readiness,
            )
        if frame.signal is None:
            return StrategyEvaluation(
                observation_id, self.name, Status.UNAVAILABLE,
                ('LEGACY_SIGNAL_RETURNED_NONE',), context,
                frame.context.expires_at, None, readiness,
            )
        candidate_values = {
            'observation_id': observation_id, 'agent': self.name,
            'context': context, 'signal': frame.signal,
            'score_basis': 'legacy_heuristic_not_probability',
        }
        candidate = CandidateSignal(
            stable_id('candidate', candidate_values), observation_id, self.name,
            context, frame.signal,
        )
        return StrategyEvaluation(observation_id, self.name, Status.READY, (),
                                  context, frame.context.expires_at,
                                  candidate, readiness)


def _metric_items(source: BookOrderFlowMetrics) -> tuple[OrderFlowMetric, ...]:
    return tuple(getattr(source, field.name) for field in fields(BookOrderFlowMetrics))


def _validate_metric(metric: OrderFlowMetric, context: EvaluationContext, *,
                     expected_name: str, expected_units: str) -> None:
    if not isinstance(metric, OrderFlowMetric):
        raise ValueError('order-flow metric has an invalid schema')
    if metric.name != expected_name or metric.units != expected_units:
        raise ValueError('order-flow metric name or units do not match its schema field')
    if (metric.schema_version != ORDER_FLOW_SCHEMA_VERSION or
            metric.calculation_version != ORDER_FLOW_CALCULATION_VERSION):
        raise ValueError('unsupported order-flow metric schema or calculation version')
    identity = (metric.provider, metric.contract_id, metric.connection_id, metric.epoch_id,
                metric.receipt_watermark, metric.provider_watermark,
                metric.event_time, metric.received_at)
    expected = (context.provider, context.contract_id, context.connection_id, context.epoch_id,
                context.receipt_watermark, context.provider_watermark,
                context.event_time, context.received_at)
    if identity != expected:
        raise ValueError('order-flow metric identity or watermark mismatch')
    if metric.event_time is None or metric.received_at is None or metric.evaluated_at is None:
        raise ValueError('order-flow metric requires event, receipt, and evaluation times')
    if metric.event_time > metric.received_at:
        raise ValueError('order-flow metric event time follows receipt time')
    if metric.evaluated_at > context.evaluated_at:
        raise ValueError('order-flow metric was evaluated after the requested context')
    if (type(metric.max_age_seconds) is not Decimal or
            not metric.max_age_seconds.is_finite() or metric.max_age_seconds <= 0):
        raise ValueError('order-flow metric requires a positive finite max age')
    if metric.value is not None and (
            type(metric.value) is not Decimal or not metric.value.is_finite()):
        raise ValueError('order-flow metric value must be finite')
    if metric.status is Status.READY and metric.value is None:
        raise ValueError('ready order-flow metric requires a value')
    if metric.status is not Status.READY and metric.value is not None:
        raise ValueError('non-ready order-flow metric cannot expose a value')


def _metric_expiry(metric: OrderFlowMetric):
    return metric.received_at + timedelta(seconds=float(metric.max_age_seconds))


BOOK_LAYOUT = (
    ('spread_points', 'points'), ('spread_ticks', 'ticks'),
    ('l1_volume_imbalance', 'ratio'), ('weighted_mid_points', 'points'),
    ('observed_n_level_imbalance', 'ratio'),
)

TRADE_LAYOUT = (
    ('buy_volume', 'contracts'), ('sell_volume', 'contracts'),
    ('unknown_volume', 'contracts'), ('observed_segment_cumulative_delta', 'contracts'),
    ('classified_delta', 'contracts'), ('classified_volume_coverage', 'ratio'),
    ('rolling_trades_per_second', 'trades/second'),
    ('rolling_contracts_per_second', 'contracts/second'),
)


def _validate_layout(metrics: tuple[OrderFlowMetric, ...], context: EvaluationContext,
                     layout: tuple[tuple[str, str], ...]) -> None:
    if len(metrics) != len(layout):
        raise ValueError('order-flow source metric count does not match its schema')
    for metric, (name, units) in zip(metrics, layout):
        _validate_metric(metric, context, expected_name=name, expected_units=units)


def _root_identity(context: EvaluationContext, *, provider, contract_id, connection_id,
                   epoch_id, receipt_watermark, event_time, received_at,
                   provider_watermark=None) -> None:
    actual = (provider, contract_id, connection_id, epoch_id, receipt_watermark,
              provider_watermark, event_time, received_at)
    expected = (context.provider, context.contract_id, context.connection_id,
                context.epoch_id, context.receipt_watermark,
                context.provider_watermark, context.event_time, context.received_at)
    if actual != expected:
        raise ValueError('order-flow source identity or watermark mismatch')


class OrderFlowAgent:
    name = 'order-flow-agent-v1'

    def evaluate(
        self,
        context: EvaluationContext,
        source: BookOrderFlowMetrics | EmpiricalDepthView | TradeFlowSnapshot,
    ) -> AgentObservation:
        if not isinstance(context, EvaluationContext):
            raise ValueError('context must be an EvaluationContext')
        if isinstance(source, EmpiricalDepthView):
            metrics, source_status, source_reasons, source_expiry = self._empirical(context, source)
            source_type = 'empirical_depth_view'
            expires_inclusively = True
        elif isinstance(source, TradeFlowSnapshot):
            metrics, source_status, source_reasons, source_expiry = self._trade(context, source)
            source_type = 'trade_flow_snapshot'
            expires_inclusively = False
        elif isinstance(source, BookOrderFlowMetrics):
            metrics = _metric_items(source)
            _validate_layout(metrics, context, BOOK_LAYOUT)
            if any(metric.empirical_basis or metric.observation_policy is not None or
                   metric.observation_policy_version is not None or
                   metric.provider_verified is False or metric.trading_authorized is False
                   for metric in metrics):
                raise ValueError('empirical book metrics require their EmpiricalDepthView')
            source_status, source_reasons = _metrics_status(metrics)
            source_expiry = min(_metric_expiry(metric) for metric in metrics)
            source_type = 'book_order_flow_metrics'
            expires_inclusively = False
        else:
            raise ValueError('unsupported order-flow source')

        expiry = min(context.expires_at, source_expiry)
        stale = (not context.fresh or context.evaluated_at > source_expiry or
                 (expires_inclusively and context.evaluated_at >= source_expiry))
        features = tuple(_metric_feature(metric, stale) for metric in metrics)
        status, reasons = (Status.STALE, ('SOURCE_EXPIRED',)) if stale else (
            source_status, source_reasons)
        if status in (Status.INVALID, Status.STALE):
            features = tuple(FeatureObservation(
                item.name, status, None, item.units, reasons, item.basis,
            ) for item in features)
        payload = freeze(source)
        if not isinstance(payload, FrozenMap):
            raise ValueError('order-flow source did not freeze to a mapping')
        values = {
            'agent': self.name, 'source_type': source_type, 'context': context,
            'source_expiry': source_expiry, 'status': status,
            'features': features, 'source_payload': payload,
        }
        return AgentObservation(stable_id('agent-observation', values), self.name,
                                status, reasons, context, expiry, features, payload)

    @staticmethod
    def _trade(context: EvaluationContext, source: TradeFlowSnapshot):
        if (source.schema_version != ORDER_FLOW_SCHEMA_VERSION or
                source.calculation_version != ORDER_FLOW_CALCULATION_VERSION):
            raise ValueError('unsupported trade-flow snapshot schema')
        _root_identity(
            context, provider=source.provider, contract_id=source.contract_id,
            connection_id=source.connection_id, epoch_id=source.epoch_id,
            receipt_watermark=source.receipt_watermark,
            provider_watermark=None, event_time=source.event_time,
            received_at=source.received_at,
        )
        metrics = tuple(getattr(source, field.name) for field in fields(TradeFlowSnapshot)
                        if isinstance(getattr(source, field.name), OrderFlowMetric))
        if not metrics:
            raise ValueError('trade-flow snapshot contains no metrics')
        _validate_layout(metrics, context, TRADE_LAYOUT)
        status = source.status if isinstance(source.status, Status) else _status(source.status)
        if any(metric.status is Status.INVALID for metric in metrics) and status is not Status.INVALID:
            raise ValueError('trade-flow source contradicts its metric status')
        expiry = min(source.received_at + timedelta(seconds=float(source.max_age_seconds)),
                     *(_metric_expiry(metric) for metric in metrics))
        return metrics, status, tuple(source.reasons), expiry

    @staticmethod
    def _empirical(context: EvaluationContext, source: EmpiricalDepthView):
        evidence = source.evidence
        adapter = source.adapter_view
        if evidence.schema_version != 1 or adapter.adapter_schema_version != 1:
            raise ValueError('unsupported empirical depth schema')
        if (adapter.provider, adapter.contract_id, adapter.connection_id, adapter.epoch_id,
                adapter.generation) != (
                evidence.provider, evidence.contract_id, evidence.connection_id,
                evidence.epoch_id, evidence.generation):
            raise ValueError('empirical evidence contradicts its adapter identity')
        envelope = adapter.last_envelope
        if envelope is None:
            raise ValueError('empirical view requires a last envelope for evaluation')
        _root_identity(
            context, provider=evidence.provider, contract_id=evidence.contract_id,
            connection_id=evidence.connection_id, epoch_id=evidence.epoch_id,
            receipt_watermark=evidence.receipt_watermark,
            provider_watermark=evidence.provider_watermark,
            event_time=evidence.event_time, received_at=evidence.received_at,
        )
        if (envelope.provider, envelope.contract_id, envelope.connection_id,
                envelope.epoch_id, envelope.receipt_sequence, envelope.provider_sequence,
                envelope.event_time, envelope.received_at) != (
                evidence.provider, evidence.contract_id, evidence.connection_id,
                evidence.epoch_id, evidence.receipt_watermark,
                evidence.provider_watermark, evidence.event_time, evidence.received_at):
            raise ValueError('empirical evidence contradicts its last envelope')
        if evidence.evaluated_at > context.evaluated_at:
            raise ValueError('empirical evidence was evaluated after the requested context')
        if evidence.provider_verified or evidence.trading_authorized or evidence.snapshot_complete:
            raise ValueError('empirical evidence contains an unauthorized capability claim')
        metrics = _metric_items(source.book_metrics) if source.book_metrics is not None else ()
        if metrics:
            _validate_layout(metrics, context, BOOK_LAYOUT)
        for metric in metrics:
            if (metric.capability_evidence_id != evidence.evidence_id or
                    metric.empirical_basis != evidence.empirical_basis or
                    metric.observation_policy != evidence.policy or
                    metric.observation_policy_version != evidence.policy_version or
                    metric.provider_verified is not False or
                    metric.trading_authorized is not False):
                raise ValueError('empirical metric labels contradict their evidence')
        status = evidence.status if isinstance(evidence.status, Status) else _status(evidence.status)
        if evidence.eligible != (status is Status.READY):
            raise ValueError('empirical eligibility contradicts evidence status')
        if status is Status.READY and not metrics:
            raise ValueError('ready empirical evidence requires book metrics')
        if status is Status.READY and any(metric.status is not Status.READY for metric in metrics):
            raise ValueError('eligible empirical evidence contains a non-ready metric')
        if status is Status.READY and (adapter.snapshot is None or
                                       not adapter.snapshot.bids or not adapter.snapshot.asks or
                                       adapter.status.value in ('invalid', 'stale', 'unavailable')):
            raise ValueError('eligible empirical evidence contradicts adapter state')
        side_times = (
            evidence.last_bid_event_time, evidence.last_bid_received_at,
            evidence.last_ask_event_time, evidence.last_ask_received_at,
        )
        if any(value is None for value in side_times):
            if status is Status.READY:
                raise ValueError('eligible empirical evidence requires both-side freshness times')
            side_origin = evidence.received_at
        else:
            side_origin = min(side_times)
        expiry = side_origin + timedelta(seconds=float(evidence.side_max_age_seconds))
        if metrics:
            expiry = min(expiry, *(_metric_expiry(metric) for metric in metrics))
        return metrics, status, tuple(evidence.reasons), expiry


def _metrics_status(metrics: tuple[OrderFlowMetric, ...]) -> tuple[Status, tuple[str, ...]]:
    statuses = tuple(metric.status for metric in metrics)
    if Status.INVALID in statuses:
        selected = Status.INVALID
    elif Status.STALE in statuses:
        selected = Status.STALE
    elif Status.READY in statuses:
        selected = Status.READY
    elif Status.WARMING in statuses:
        selected = Status.WARMING
    else:
        selected = Status.UNAVAILABLE
    reasons = tuple(dict.fromkeys(
        reason for metric in metrics if metric.status is selected for reason in metric.reasons
    ))
    return selected, reasons


def _metric_feature(metric: OrderFlowMetric, stale: bool) -> FeatureObservation:
    if stale:
        return FeatureObservation(metric.name, Status.STALE, None, metric.units,
                                  ('SOURCE_EXPIRED',), metric.calculation_version)
    return FeatureObservation(metric.name, metric.status,
                              metric.value if metric.status is Status.READY else None,
                              metric.units, tuple(metric.reasons), metric.calculation_version)

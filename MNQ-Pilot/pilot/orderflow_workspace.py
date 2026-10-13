"""Receipt-aware observational charts. No broker, strategy or account authority.

The existing Market owns candle, footprint, ATR and value-area arithmetic. This
projection retains completed footprints and explicit coverage; it never seeds
trade volume from OHLCV. Anonymous liquidity is not institutional identity.
"""
from collections import deque
from copy import deepcopy
from dataclasses import asdict
from datetime import datetime, timezone
from decimal import Decimal
import math

from .domain import stamp, trading_day
from .market import Market
from .market_data import TradeEvent
from .depth_contracts import DepthEnvelope
from .empirical_depth import EmpiricalDepthObserver, EmpiricalDepthConfig
from .depth_transport import DepthTransport


VERSION = 'orderflow-workspace-v3-processing-availability'
MAX_LEVELS = 4096
MAX_WINDOW_TRADES = 50000


def feature(value, units, basis, status='ready'):
    return {'value': value, 'units': units, 'basis': basis, 'status': status}


def price_rows(footprint):
    return [{'price': p, 'buy': v[0], 'sell': v[1], 'unknown': v[2],
             'total': sum(v), 'delta': v[0]-v[1]} for p, v in sorted(footprint.items())]


def footprint_bar(market):
    levels = price_rows(market.footprint)
    return {'timestamp': market.current.timestamp, 'levels': levels,
            **{k: sum(row[k] for row in levels) for k in ('buy', 'sell', 'unknown', 'total', 'delta')}}


class OrderflowWorkspace:
    """Single writer; output is detached. Clock is supplied for deterministic replay."""
    def __init__(self, contract_id, connection_id, *, epoch_id=None):
        for value in (contract_id, connection_id):
            if not isinstance(value, str) or not value.strip() or len(value) > 160:
                raise ValueError('Missing or oversized market identity')
        self.contract_id, self.connection_id = contract_id, connection_id
        self.epoch_id = epoch_id or connection_id
        self.market = Market()
        self.footprints = deque(maxlen=120)
        self.profile_sides = {}
        self.trades = deque()
        self.candle_vwaps = {}
        self.observed_volume = 0
        self.observed_pv = self.observed_p2v = Decimal(0)
        self.first = self.last = self.available_at = None
        self.accepted = self.rejected = 0
        self.conservative_availability_records = 0
        self.issues = []
        self.invalid = False
        self.depth = None
        self.completed_depth = None
        self.depth_transport = DepthTransport()
        self.depth_fault = None
        self.depth_transport_fault = None
        self.quote = None

    def invalidate(self, reason):
        self.invalid = True
        if reason not in self.issues:
            self.issues.append(reason)

    def _advance(self, now):
        now = stamp(now)
        if self.available_at is not None and now < self.available_at:
            self.invalidate('REGRESSING_STREAM_AVAILABILITY')
            raise ValueError('Regressing stream availability')
        self.available_at = now
        return now

    def _vwap(self):
        if not self.observed_volume:
            return {'vwap': None, 'vwap_stddev': None}
        mean = self.observed_pv / self.observed_volume
        variance = max(Decimal(0), self.observed_p2v / self.observed_volume - mean * mean)
        return {'vwap': float(mean), 'vwap_stddev': float(variance.sqrt())}

    def apply_trade(self, event, processed_at):
        self.depth_transport.require_complete()
        if not isinstance(event, TradeEvent):
            raise ValueError('Typed trade required')
        now = stamp(processed_at)
        if (event.contract_id != self.contract_id or event.connection_id != self.connection_id or
                event.provider != 'projectx'):
            self.invalidate('MIXED_IDENTITY')
            raise ValueError('Mixed market identity')
        if (type(event.volume) is not int or event.volume <= 0 or type(event.side) is not int or
                event.side not in (-1, 0, 1) or not math.isfinite(event.price) or event.price <= 0 or
                abs(event.price * 4 - round(event.price * 4)) > 1e-6):
            self.invalidate('INVALID_TRADE')
            raise ValueError('Invalid trade geometry')
        if now < max(event.received_at, event.timestamp):
            self.invalidate('FUTURE_TRADE')
            raise ValueError('Trade is not available yet')
        if self.last and (event.sequence <= self.last.sequence or
                          event.timestamp < self.last.timestamp or
                          event.received_at < self.last.received_at or now < self.available_at):
            self.invalidate('REGRESSING_RECEIPT')
            raise ValueError('Duplicate or regressing receipt')
        self._advance(now)
        if self.last and event.sequence != self.last.sequence + 1:
            self.invalidate('RECEIPT_GAP')
        if self.last and trading_day(event.timestamp) != trading_day(self.last.timestamp):
            self.market = Market()
            self.footprints.clear()
            self.profile_sides.clear()
            self.candle_vwaps.clear()
            self.observed_volume = 0
            self.observed_pv = self.observed_p2v = Decimal(0)
            self.trades.clear()
            self.first = None
            self.quote = None
            # A calendar/session rollover is not a fresh depth connection and
            # must not clear a latched fault or invent a new book generation.
        if self.last and (event.timestamp-self.last.timestamp).total_seconds() > 10:
            if 'TRADE_SILENCE_OBSERVED' not in self.issues:
                self.issues.append('TRADE_SILENCE_OBSERVED')
        cutoff = event.timestamp.timestamp()-60
        while self.trades and self.trades[0].timestamp.timestamp() < cutoff:
            self.trades.popleft()
        if len(self.trades) >= MAX_WINDOW_TRADES:
            self.invalidate('ROLLING_TRADE_BOUND')
            raise ValueError('Rolling trade bound exceeded without discarding observations')
        bucket = event.timestamp.replace(second=0, microsecond=0).isoformat()
        if self.market.current and self.market.current.timestamp != bucket:
            self.footprints.append(footprint_bar(self.market))
            self.candle_vwaps[self.market.current.timestamp] = self._vwap()
            while len(self.candle_vwaps) > 600:
                del self.candle_vwaps[next(iter(self.candle_vwaps))]
        if event.price not in self.profile_sides and len(self.profile_sides) >= MAX_LEVELS:
            self.invalidate('PROFILE_LEVEL_BOUND')
            raise ValueError('Profile level bound exceeded')
        self.market.update(event.to_print())
        exact_price = Decimal(str(event.price))
        self.observed_volume += event.volume
        self.observed_pv += exact_price * event.volume
        self.observed_p2v += exact_price * exact_price * event.volume
        sides = self.profile_sides.setdefault(event.price, [0, 0, 0])
        sides[0 if event.side == 1 else 1 if event.side == -1 else 2] += event.volume
        self.first = self.first or event
        self.last, self.available_at = event, now
        self.accepted += 1
        self.trades.append(event)

    def apply_depth(self, payload, envelope, phase='post_ack', *, processed_at=None, transport_batch=None):
        if (not isinstance(envelope, DepthEnvelope) or envelope.contract_id != self.contract_id or
                envelope.connection_id != self.connection_id or envelope.epoch_id != self.epoch_id):
            raise ValueError('Depth identity differs from chart stream')
        now = stamp(processed_at or envelope.received_at)
        if now < max(envelope.received_at, envelope.event_time):
            self.invalidate('FUTURE_DEPTH')
            raise ValueError('Depth is not available yet')
        self._advance(now)
        try:
            self.depth_transport.accept(envelope, phase, transport_batch)
        except ValueError as error:
            self.depth_transport_fault = str(error)
            if self.depth_fault is None:
                self.depth_fault = {'reason': self.depth_transport_fault,
                                    'receipt_sequence': envelope.receipt_sequence,
                                    'received_at': envelope.received_at.isoformat(),
                                    'transport_batch': None}
            self.invalidate('DEPTH_TRANSPORT_INTEGRITY_FAILED')
            raise
        if self.depth is None:
            self.depth = EmpiricalDepthObserver(self.contract_id, self.connection_id, self.epoch_id,
                config=EmpiricalDepthConfig(policy_version='3-complete-transport-availability'))
        # A validated local message is the publication boundary, not an exchange
        # snapshot/sequence claim. No intermediate ladder or metrics are exposed.
        result = self.depth.apply(payload, envelope, phase, processed_at=now if processed_at else None,
                                  transport_pending=self.depth_transport.pending is not None)
        if self.depth_transport.pending is None:
            # Keep one committed publication, not the in-flight mutable ladder.
            # Its own side clocks still expire when projected at a later time.
            self.completed_depth = deepcopy(self.depth)
        if result.evidence.status.value in ('invalid', 'stale') and self.depth_fault is None:
            self.depth_fault = {'reason': ', '.join(result.evidence.reasons),
                                'receipt_sequence': envelope.receipt_sequence,
                                'received_at': envelope.received_at.isoformat(),
                                'transport_batch': deepcopy(transport_batch)}

    def apply_quote(self, bid, ask, at, received_at, *, processed_at=None, side_times=None):
        self.depth_transport.require_complete()
        if any(type(p) not in (int, float) or not math.isfinite(p) or p <= 0 or
               abs(p*4-round(p*4)) > 1e-6 for p in (bid, ask)) or bid > ask:
            raise ValueError('Invalid quote')
        at, received_at = stamp(at), stamp(received_at)
        times = tuple(stamp(t) for t in side_times) if side_times is not None else (at, received_at)
        if len(times) not in (2, 4):
            raise ValueError('Invalid quote side timestamps')
        now = stamp(processed_at) if processed_at is not None else max(times)
        if now < max(times):
            self.invalidate('FUTURE_QUOTE')
            raise ValueError('Quote is not available yet')
        if self.quote and (at < self.quote[2] or received_at < self.quote[3]):
            raise ValueError('Quote regression')
        self._advance(now)
        self.quote = (bid, ask, at, received_at, times)

    def snapshot(self, now, *, archived=False):
        now = stamp(now)
        if self.available_at and now < self.available_at:
            raise ValueError('Cannot project future input into an earlier snapshot')
        fresh = self.last is not None and 0 <= (now-max(self.last.timestamp, self.last.received_at)).total_seconds() <= 10
        status = 'invalid' if self.invalid else 'unavailable' if self.last is None else 'archived' if archived else 'live' if fresh else 'stale'
        eligible = self.last is not None and not self.invalid and (fresh or archived)
        feature_status = 'ready' if eligible else 'invalid' if self.invalid else 'unavailable' if self.last is None else 'stale'
        basis = 'provider_classified_observed_trades; incomplete_session'
        rows = price_rows(self.profile_sides)
        total = sum(r['total'] for r in rows)
        unknown = sum(r['unknown'] for r in rows)
        area = self.market.value_area() or {'poc': None, 'vah': None, 'val': None}
        observed_vwap = sum(r['price']*r['total'] for r in rows)/total if total else None
        candles = [{**asdict(b), 'complete': True, **self.candle_vwaps.get(b.timestamp, {'vwap': None, 'vwap_stddev': None})} for b in self.market.bars]
        if self.market.current:
            candles.append({**asdict(self.market.current), 'complete': False, **self._vwap()})
        fps = list(self.footprints)
        if self.market.current:
            fps.append(footprint_bar(self.market))
        profile = {'levels': rows, **area, 'vwap': observed_vwap, 'total': total,
                   'coverage': 'observed_trades_only', 'start': self.first.timestamp.isoformat() if self.first else None,
                   'end': self.last.timestamp.isoformat() if self.last else None,
                   'value_area_fraction': .70, 'classification': 'provider_reported_not_institutional'}
        def metric(value, units='ratio', why=basis, available=True):
            return feature(value if eligible and available else None, units, why,
                           feature_status if available else 'unavailable')
        window = list(self.trades)
        rolling_total = sum(t.volume for t in window)
        rolling_unknown = sum(t.volume for t in window if t.side == 0)
        delta = sum(t.volume*t.side for t in window)
        elapsed = (self.last.timestamp-self.first.timestamp).total_seconds() if self.first else 0
        features = {
            'observed_vwap_distance': metric(self.last.price-observed_vwap if total else None, 'points'),
            'classified_delta': metric(sum(r['delta'] for r in rows), 'contracts'),
            'classification_coverage': metric((total-unknown)/total if total else None),
            'delta_ratio_60s': metric(delta/rolling_total if rolling_total else None,
                                     available=elapsed >= 60 and rolling_unknown == 0 and rolling_total > 0),
            'trade_intensity_60s': metric(len(window)/60, 'trades/second', available=elapsed >= 60),
            'volume_velocity_60s': metric(rolling_total/60, 'contracts/second', available=elapsed >= 60),
            'price_change_60s': metric(self.last.price-window[0].price if window else None, 'points', available=elapsed >= 60 and bool(window)),
            'observed_atr_14': metric(self.market.atr, 'points', available=len(self.market.bars) >= 14),
            'poc_distance': metric(self.last.price-area['poc'] if total else None, 'points'),
            'value_area_location': metric((self.last.price-area['val'])/(area['vah']-area['val']) if total and area['vah'] != area['val'] else None,
                                          available=bool(total and area['vah'] != area['val'])),
            'gamma_exposure': feature(None, 'requires_options_units', 'Point-in-time options dataset required', 'unavailable'),
        }
        if self.market.current:
            b = self.market.current
            features['candle_body_ratio'] = metric((b.close-b.open)/max(.25, b.high-b.low))
            features['range_points'] = metric(b.high-b.low, 'points')
        if self.quote and all(0 <= (now-t).total_seconds() <= 2 for t in self.quote[4]):
            features['spread_ticks'] = metric((self.quote[1]-self.quote[0])*4, 'ticks', 'same_connection_quote')
        else:
            features['spread_ticks'] = feature(None, 'ticks', 'Fresh same-connection quote required', 'unavailable')
        liquidity = {'status': 'unavailable', 'reason': 'No synchronized depth observations', 'levels': [],
                     'basis': 'visible_anonymous_liquidity_not_institutional_orders'}
        if self.depth:
            view = deepcopy(self.depth).view(now=now)
            pending = self.depth_transport.pending is not None
            committed = pending and self.completed_depth is not None and view.evidence.status.value not in ('invalid', 'stale')
            if committed:
                view = deepcopy(self.completed_depth).view(now=now)
            evidence, book = view.evidence, view.adapter_view.snapshot
            liquidity.update(status=evidence.status.value, reason=', '.join(evidence.reasons),
                             provider_verified=False, snapshot_complete=False,
                             as_of=evidence.received_at.isoformat() if evidence.received_at else None)
            if evidence.eligible and book and eligible:
                liquidity['levels'] = [{'price': float(v.price_ticks*book.tick_size), 'side': side, 'quantity': v.quantity}
                                       for side, levels in (('bid', book.bids), ('ask', book.asks)) for v in levels[:30]]
            if view.book_metrics:
                for key, value in vars(view.book_metrics).items():
                    features[key] = feature(float(value.value) if value.value is not None and eligible else None,
                                            value.units, 'empirical_depth; provider_unverified',
                                            value.status.value if eligible else feature_status)
            liquidity['transport'] = self.depth_transport.summary()
            liquidity['publication'] = {'basis': 'last_complete_local_message',
                                        'pending_update': pending,
                                        'receipt_watermark': evidence.receipt_watermark}
            liquidity['first_fault'] = deepcopy(self.depth_fault)
            liquidity['recovery'] = {
                'required': bool(self.depth_transport_fault) or evidence.status.value in ('invalid', 'stale'),
                'automatic_recovery': False,
                'action': 'Start a fresh market-only capture with a new connection; preserve this archive. '
                          'Rebuild both sides and pass warmup/freshness checks before using depth.',
                'launcher': 'Collect-Orderflow-Research.cmd',
                'scope': 'market_data_only; no_broker_orders'}
            if self.depth_transport_fault:
                liquidity.update(status='invalid', reason=self.depth_transport_fault, levels=[])
            elif pending and not committed and evidence.status.value not in ('invalid', 'stale'):
                liquidity.update(status='unavailable', reason='DEPTH_TRANSPORT_GROUP_INCOMPLETE', levels=[])
                for key in vars(view.book_metrics) if view.book_metrics else ():
                    features[key].update(value=None, status='unavailable')
        for name in ('l1_volume_imbalance', 'weighted_mid_points', 'observed_n_level_imbalance'):
            features.setdefault(name, feature(None, 'ratio' if 'imbalance' in name else 'points',
                                             'Synchronized eligible depth required', 'unavailable'))
        agents = [{'id': 'tape', 'name': 'Trade flow', 'status': feature_status,
                   'detail': f'{self.accepted} receipts; provider trade-side classifications retained',
                   'as_of': self.available_at.isoformat() if self.available_at else None,
                   'metrics': {k: features[k] for k in ('delta_ratio_60s', 'classification_coverage', 'trade_intensity_60s')}},
                  {'id': 'auction', 'name': 'Auction & profile', 'status': feature_status,
                   'detail': 'Received-trade profile; not a complete historical session', 'as_of': profile['end'],
                   'metrics': {k: features[k] for k in ('poc_distance', 'observed_vwap_distance')}},
                  {'id': 'liquidity', 'name': 'Visible liquidity', 'status': liquidity['status'],
                   'detail': liquidity['reason'], 'as_of': liquidity.get('as_of'),
                   'metrics': {k: features[k] for k in ('l1_volume_imbalance', 'observed_n_level_imbalance')}},
                  {'id': 'gamma', 'name': 'Options context', 'status': 'unavailable',
                   'detail': 'No synchronized options dataset; gamma is not inferred from futures volume',
                   'as_of': None, 'metrics': {'gamma_exposure': features['gamma_exposure']}}]
        return {'schema_version': 1, 'version': VERSION, 'status': status,
                'reason': '; '.join(self.issues) or None, 'as_of': now.isoformat(),
                'source': {'provider': 'projectx', 'contract_id': self.contract_id,
                           'connection_id': self.connection_id, 'first_at': profile['start'], 'last_at': profile['end'],
                           'scope': 'received_trade_segment; local_receipt_continuity_only',
                           'availability_basis': 'max_original_processing_event_receipt; conservative_replay_not_original_runtime_parity',
                           'conservative_availability_records': self.conservative_availability_records},
                'candles': candles, 'footprints': fps, 'profile': profile, 'liquidity': liquidity,
                'features': features, 'agents': agents,
                'coverage': {'accepted': self.accepted, 'rejected': self.rejected,
                             'unknown_side_volume': unknown, 'issues': list(self.issues),
                             'contiguous': not self.invalid and 'TRADE_SILENCE_OBSERVED' not in self.issues,
                             'full_session': False, 'exchange_continuity_verified': False},
                'research': {'status': 'unavailable', 'reason': 'No evaluated challenger', 'latest': None},
                'execution': {'status': 'disarmed', 'reason': 'Research model has no broker authority'}}

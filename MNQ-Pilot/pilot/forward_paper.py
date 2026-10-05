"""Isolated prospective research. Shared signals, existing tick-paper execution.

No broker client or order adapter belongs in this module. A run never resumes
an open position across a continuity break or reuses an earlier run directory.
"""
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import timedelta, time
import hashlib
import json
from pathlib import Path

from .backtest import CandleMarket, summarize
from .coverage_calendar import default_calendar
from .domain import NY, stamp, trading_day
from .engine import Engine
from .journal import Journal
from .market import Market
from .market_data import TradeEvent
from .research_strategies import Variant, observe, signal_for

VERSION = 'prospective-tick-paper-v2'


def file_digest(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def load_candidates(path):
    raw = Path(path).read_bytes()
    rows = json.loads(raw)
    specs = tuple(Variant(**row['variant']) for row in rows)
    if len(specs) != 18 or len({s.identity for s in specs}) != 18:
        raise ValueError('Require the complete frozen eighteen-candidate shortlist')
    if any(s.identity != row['variant_id'] for s, row in zip(specs, rows)):
        raise ValueError('Candidate identity mismatch')
    return specs, hashlib.sha256(raw).hexdigest()


class ForwardMarket(Market):
    def __init__(self, cfg, spec, start):
        super().__init__(cfg)
        self.spec = spec
        self.features = CandleMarket(cfg)
        start = stamp(start)
        self.complete_from = start.replace(second=0, microsecond=0)
        if start != self.complete_from:
            self.complete_from += timedelta(minutes=1)
        self.observation = None
        self.receipt = None
        self.identity = None

    @property
    def atr(self):
        return self.features.atr

    def update(self, p):
        closed = super().update(p)
        self.observation = None
        if closed and stamp(closed.timestamp) >= self.complete_from:
            self.features.append_bar(closed)
            self.observation = observe(self.features, *self.spec.entry_key)
        return closed

    def signals(self, cfg):
        if self.observation is None:
            return []
        # A decision cannot become eligible before its triggering receipt.
        for_signal = replace(self.observation, timestamp=self.receipt.isoformat())
        signals = signal_for(for_signal, self.spec)
        for signal in signals:
            signal.reason = 'Frozen research hypothesis; simulated execution only'
            signal.setup_context.update(
                provenance_status='observed_provider_trades',
                forward_version=VERSION, input_identity=self.identity,
                feature_completed_at=self.observation.timestamp,
                decision_received_at=self.receipt.isoformat(),
                vwap_basis='completed-minute HLC3, matching offline hypotheses')
        return signals


class ForwardStudy:
    """Single-consumer owner; callbacks must enqueue rather than call concurrently."""
    def __init__(self, cfg, specs, contract, start, calendar=None):
        self.cfg = deepcopy(cfg)
        self.specs = tuple(specs)
        self.contract = contract
        self.calendar = calendar or default_calendar()
        self.engines = {}
        self.curves = {s.identity: [] for s in specs}
        self.censored = {}
        self.previous = None
        self.connection = None
        self.sequence = 0
        self.boundaries = []
        self.started = stamp(start)
        self.count = 0
        self.rejected = 0
        try:
            for spec in specs:
                journal = Journal(':memory:')
                engine = Engine(deepcopy(cfg), journal, 'forward_research_paper')
                engine.market = ForwardMarket(engine.cfg, spec, start)
                engine.armed = True
                self.engines[spec.identity] = engine
        except BaseException:
            self.close()
            raise

    def boundary(self, reason, at):
        at = stamp(at)
        self.boundaries.append({'reason': reason, 'at': at.isoformat()})
        for key, engine in self.engines.items():
            engine.cancel_pending('Forward continuity break: ' + reason)
            if engine.position and key not in self.censored:
                self.censored[key] = {'reason': reason, 'at': at.isoformat(),
                                      'position': deepcopy(engine.position)}
                engine.armed = False
            if key not in self.censored:
                engine.market = ForwardMarket(engine.cfg, engine.market.spec, at)
        self.previous = None

    def accept(self, event, processed_at):
        if not isinstance(event, TradeEvent) or event.provider != 'projectx' or event.contract_id != self.contract:
            raise ValueError('Forward input identity mismatch')
        processed_at = stamp(processed_at)
        if event.connection_id != self.connection:
            self.boundary('connection_epoch', event.received_at)
            self.connection, self.sequence = event.connection_id, 0
        if event.sequence <= self.sequence:
            raise ValueError('Duplicate/regressing receipt sequence')
        self.sequence = event.sequence
        age = (event.received_at - event.timestamp).total_seconds()
        queued = (processed_at - event.received_at).total_seconds()
        if not -1 <= age <= self.cfg.stale_seconds or not 0 <= queued <= 2:
            self.rejected += 1
            self.boundary('stale_or_future_input', processed_at)
            return False
        if self.previous:
            gap = (event.timestamp - self.previous.timestamp).total_seconds()
            if gap < 0:
                self.rejected += 1
                self.boundary('out_of_order', event.received_at)
                return False
            if gap > self.cfg.stale_seconds:
                self.boundary('trade_silence', event.received_at)
        self.previous = event
        session = self.calendar.session(trading_day(event.timestamp))
        if not session.verified or not any(a <= event.timestamp < b for a, b in session.intervals):
            self.boundary('calendar_unavailable_or_closed', event.received_at)
            return False
        local = event.timestamp.astimezone(NY)
        if self.cfg.paper_session == 'ny' and not time(9, 30) <= local.time() < time(15, 56):
            return False
        self.count += 1
        for key, engine in self.engines.items():
            if key in self.censored:
                continue
            engine.market.receipt = max(event.received_at, event.timestamp)
            engine.market.identity = event.metadata()
            engine.on_print(event.to_print())
            # Preserve hypotheses even when an account guard returns before scan.
            for signal in engine.market.signals(engine.cfg):
                engine.journal.event('forward_observation', {
                    'signal': asdict(signal), 'account_gate_after_tick': engine.entry_block(event.timestamp),
                    'receipt_id': event.metadata()['event_id']}, event.received_at.isoformat())
            minute = event.timestamp.replace(second=0, microsecond=0).isoformat()
            equity = engine.balance + engine.unrealized(event.price)
            if engine.position:
                equity -= engine.position['remaining'] * engine.cfg.commission_rt / 2
            row = {'timestamp': minute, 'equity': round(equity, 2)}
            if self.curves[key] and self.curves[key][-1]['timestamp'] == minute:
                self.curves[key][-1] = row
            else:
                self.curves[key].append(row)
        return True

    def report(self, final=False):
        results = []
        for spec in self.specs:
            key = spec.identity
            engine = self.engines[key]
            if final:
                engine.cancel_pending('Forward run ended; no cross-run entry')
            trades, decisions = engine.journal.trades(), engine.journal.decisions()
            incomplete = key in self.censored or bool(final and engine.position)
            metrics = summarize(trades, self.curves[key], decisions, self.cfg.starting_balance)
            results.append({'variant_id': key, 'variant': asdict(spec),
                            'status': 'censored' if incomplete else 'observation_complete' if final else 'observing',
                            'metrics': None if incomplete else metrics,
                            'partial_closed_metrics': metrics if incomplete else None,
                            'censoring': self.censored.get(key) or (
                                {'reason': 'run_ended_with_open_exposure'} if incomplete else None),
                            'open_position': deepcopy(engine.position),
                            'pending': deepcopy(engine.pending), 'trades': trades,
                            'observations': [json.loads(row[0]) for row in engine.journal.db.execute(
                                "SELECT payload FROM events WHERE kind='forward_observation' ORDER BY id")],
                            'decisions': decisions, 'equity_curve': self.curves[key],
                            'completed_feature_bars': len(engine.market.features.bars)})
        return {'version': VERSION, 'mode': 'live_data_simulated_orders',
                'final': final, 'accepted_prints': self.count,
                'paper_session': self.cfg.paper_session,
                'session_comparison': 'extended-session experiment; not NY baseline' if self.cfg.paper_session == 'all' else 'NY baseline',
                'rejected_inputs': self.rejected, 'boundaries': self.boundaries,
                'candidates': results, 'promotion_eligible': False,
                'broker_orders_enabled': False,
                'fill_policy': 'shared Engine next eligible print after decision receipt; configured slippage; trade-through targets',
                'comparison_limit': 'tick fills differ from historical OHLC fills; no queue/spread execution certification',
                'drawdown_basis': 'minute sampled tick-paper equity',
                'calendar_digest': self.calendar.digest}

    def close(self):
        for engine in self.engines.values():
            engine.journal.close()

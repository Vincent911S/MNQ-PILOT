"""Nautilus quote replay of previously frozen shadow decisions. Never broker I/O."""
from datetime import datetime, timezone, timedelta
from importlib.metadata import version
import json
from pathlib import Path

from .combined_policy import VirtualAccount, VARIANTS, number
from .domain import trading_day
from .learned_data import utc, write_json
from .nautilus_offline import NAUTILUS_VERSION, simulation_symbol, _utc_ns, _report


def native_preflight():
    if version('nautilus_trader') != NAUTILUS_VERSION:
        raise ValueError('Nautilus version differs from pinned experiment')
    from nautilus_trader.backtest.engine import BacktestEngine
    return BacktestEngine


def simulate(contract, quotes, decisions, variant, *, streaming=False, risk_window_start=None):
    """Completed retained quote sample; decisions only become available after inference."""
    if variant not in VARIANTS or not quotes or len(quotes) > 250000:
        raise ValueError('Variant and nonempty quote evidence required')
    if any(not all(number(q[k]) and q[k]>0 and abs(q[k]*4-round(q[k]*4))<1e-6 for k in ('bid','ask'))
           or q['bid']>q['ask'] for q in quotes):
        raise ValueError('Invalid quote geometry')
    # A transport batch may give multiple ordered quotes the same availability.
    # Preserve their receipt order and clocks; only actual regression is invalid.
    if any(utc(b['available_at']) < utc(a['available_at']) for a,b in zip(quotes,quotes[1:])):
        raise ValueError('Regressing quote availability')
    if any(utc(b['available_at']) == utc(a['available_at']) and
           (a['bid'], a['ask']) != (b['bid'], b['ask']) for a,b in zip(quotes,quotes[1:])):
        raise ValueError('Distinct-price quote availability tie requires separate validation')
    session = trading_day(utc(quotes[0]['available_at']))
    started_at = utc(quotes[0]['available_at'])
    if risk_window_start is not None:
        prior = utc(risk_window_start)
        if prior > started_at or trading_day(prior) != session:
            raise ValueError('Invalid inherited risk window')
        started_at = prior
    if any(trading_day(utc(q['available_at'])) != session for q in quotes):
        raise ValueError('Quote session boundary')
    backend = native_preflight()
    from nautilus_trader.backtest.models.fee import PerContractFeeModel
    from nautilus_trader.backtest.models.latency import LatencyModel
    from nautilus_trader.common.config import LoggingConfig
    from nautilus_trader.config import BacktestEngineConfig
    from nautilus_trader.model.data import QuoteTick
    from nautilus_trader.model.enums import AccountType, AssetClass, BookType, OmsType, OrderSide, OrderType, ContingencyType
    from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
    from nautilus_trader.model.instruments.futures_contract import FuturesContract
    from nautilus_trader.model.objects import Currency, Money, Price, Quantity
    from nautilus_trader.trading.strategy import Strategy
    symbol = simulation_symbol(contract); venue = Venue('SIM'); usd = Currency.from_str('USD')
    iid = InstrumentId.from_str(symbol+'.SIM')
    instrument = FuturesContract(instrument_id=iid,raw_symbol=Symbol(symbol),asset_class=AssetClass.INDEX,
        currency=usd,price_precision=2,price_increment=Price.from_str('0.25'),multiplier=Quantity.from_int(2),
        lot_size=Quantity.from_int(1),underlying='MNQ',activation_ns=0,
        expiration_ns=_utc_ns(quotes[-1]['available_at'])+86400_000_000_000,ts_event=0,ts_init=0)
    pending = sorted((d for d in decisions if d.get('variant')==variant and d.get('status')=='candidate'),
                     key=lambda d: utc(d['decision_at']))
    if len(pending)>1500: raise ValueError('Decision bound exceeded')

    class ShadowStrategy(Strategy):
        def __init__(self):
            super().__init__()
            self.account=VirtualAccount(session); self.index=0; self.owner=None
            self.events=[]; self.fills=[]; self.cash=0.; self.open_qty=0.; self.exit_requested=False
            self.closed_cash=None;self.last_at=None
        def on_start(self): self.subscribe_quote_ticks(iid)
        def on_quote_tick(self,tick):
            at=datetime.fromtimestamp(tick.ts_init/1e9,timezone.utc)
            bid,ask=float(tick.bid_price),float(tick.ask_price)
            if self.last_at and (at-self.last_at).total_seconds()>2:
                self.account.censored=True
            self.last_at=at
            duration_expired=(at-started_at).total_seconds()>=self.account.limits['duration_minutes']*60
            if self.owner and self.closed_cash is not None:
                if not self.cache.orders_open(instrument_id=iid) and not self.cache.positions_open(instrument_id=iid):
                    self.account.settle(self.closed_cash,flat_verified=True)
                    self.events.append({'reason':'SIM_POSITION_CLOSED','net_usd':self.closed_cash})
                    self.owner=None;self.closed_cash=None
            if self.owner:
                marked=self.cash+self.open_qty*(bid if self.open_qty>0 else ask)*2-abs(self.open_qty)*.61
                if self.open_qty and not self.exit_requested and (
                        duration_expired or self.account.censored or
                        (at-self.owner['sent_at']).total_seconds() >= self.account.limits['hold_seconds'] or
                        self.account.net+marked <= -self.account.limits['daily_loss'] or
                        self.account.net+marked <= -2000+self.account.limits['reserve'] or
                        self.account.net+marked >= self.account.limits['daily_profit']):
                    self.cancel_all_orders(iid); self.close_all_positions(iid)
                    self.exit_requested=True
                elif self.closed_cash is None and not self.open_qty and (at-self.owner['sent_at']).total_seconds() >= self.account.limits['entry_seconds']:
                    self.cancel_all_orders(iid)
                    # Unresolved native order state must not silently free ownership.
                    if not self.cache.orders_open(instrument_id=iid) and not self.cache.positions_open(instrument_id=iid):
                        self.account.settle(0.,flat_verified=True); self.owner=None
            while self.index<len(pending) and utc(pending[self.index]['decision_at'])<=at:
                d=pending[self.index];self.index+=1
                if duration_expired:
                    self.events.append({'decision_at':d['decision_at'],'reason':'DURATION_LIMIT'});continue
                qty,reason=self.account.size(d,at,bid,ask)
                if not qty:
                    self.events.append({'decision_at':d['decision_at'],'reason':reason,'at':at.isoformat()});continue
                side=d['side'];entry=ask if side==1 else bid
                order=self.order_factory.bracket(instrument_id=iid,
                    order_side=OrderSide.BUY if side==1 else OrderSide.SELL,quantity=Quantity.from_int(qty),
                    entry_order_type=OrderType.LIMIT,entry_price=Price.from_str(f'{entry:.2f}'),
                    sl_trigger_price=Price.from_str(f"{entry-side*d['stop_ticks']*.25:.2f}"),
                    tp_price=Price.from_str(f"{entry+side*d['target_ticks']*.25:.2f}"),
                    contingency_type=ContingencyType.OCO,tp_post_only=False)
                self.account.reserve();self.owner={'sent_at':at,'decision':d,'quantity':qty}
                self.cash=0.;self.open_qty=0.;self.exit_requested=False
                self.events.append({'decision_at':d['decision_at'],'at':at.isoformat(),'quantity':qty,'reason':'SIM_BRACKET_SUBMITTED'})
                self.submit_order_list(order)
        def on_order_filled(self,event):
            side=1 if event.order_side==OrderSide.BUY else -1
            qty=float(event.last_qty);px=float(event.last_px)
            self.cash-=side*qty*px*2+qty*.61;self.open_qty+=side*qty
            self.fills.append({'at_ns':event.ts_event,'side':side,'quantity':qty,'price':px,
                               'order_id':str(event.client_order_id)})
        def on_position_closed(self,event):
            if not self.owner: raise ValueError('Unowned simulated exit')
            # Position-closed events are native confirmations; verify terminal orders at the next quote.
            self.closed_cash=self.cash;self.open_qty=0.

    engine=backend(BacktestEngineConfig(logging=LoggingConfig(log_level='ERROR')))
    try:
        engine.add_venue(venue=venue,oms_type=OmsType.NETTING,account_type=AccountType.MARGIN,
            starting_balances=[Money(50000,usd)],base_currency=usd,book_type=BookType.L1_MBP,
            bar_execution=False,queue_position=False,
            fee_model=PerContractFeeModel(commission=Money(.61,usd)),
            latency_model=LatencyModel(base_latency_nanos=1,insert_latency_nanos=0))
        engine.add_instrument(instrument)
        def tick(q):
            return QuoteTick(instrument_id=iid,bid_price=Price.from_str(f"{q['bid']:.2f}"),
                ask_price=Price.from_str(f"{q['ask']:.2f}"),bid_size=Quantity.from_int(10000),
                ask_size=Quantity.from_int(10000),ts_event=_utc_ns(q['available_at']),ts_init=_utc_ns(q['available_at']))
        strategy=ShadowStrategy();engine.add_strategy(strategy)
        def snapshot():
            return {'engine':'NautilusTrader','version':NAUTILUS_VERSION,'variant':variant,
            'net_usd':strategy.account.net, 'risk_window_start':started_at.isoformat(),
            'open_quantity':strategy.open_qty, 'last_quote':stream.last_quote,
            'marked_trade_net_usd':(strategy.cash+strategy.open_qty*(stream.last_quote['bid'] if strategy.open_qty>0 else stream.last_quote['ask'])*2-abs(strategy.open_qty)*.61) if strategy.open_qty and stream.last_quote else None,'attempts':strategy.account.entries,'losses':strategy.account.losses,
            'fills':strategy.fills,'events':strategy.events,'orders_enabled':False,
            'open_orders':len(engine.cache.orders_open(instrument_id=iid)),
            'open_positions':len(engine.cache.positions_open(instrument_id=iid)),
            'orders':_report(engine.trader.generate_orders_report()),
            'censored':strategy.account.active or strategy.account.censored,
            'unconsumed_decisions':len(pending)-strategy.index,
            'limitations':['L1 displayed sizes assumed 10000: no depth/queue/partial-fill assurance.',
                'Native commission $0.61 per contract/side; no additional slippage modeled.',
                'Quotes use causal receipt/processing time; no broker execution certification.',
                'Instrument lifecycle is a simulation sentinel; outcomes are research only.']}
        stream = NativeStream(engine, strategy, pending, variant, session, tick, snapshot)
        stream.push(quotes)
        if streaming:
            return stream
        engine.end()
        return snapshot()
    except BaseException:
        if streaming: engine.dispose()
        raise
    finally:
        if not streaming:
            engine.dispose()



class NativeStream:
    """One thread owns the native engine across batches; no broker transport."""
    def __init__(self, engine, strategy, pending, variant, session, tick, snapshot):
        self.engine, self.strategy, self.pending = engine, strategy, pending
        self.variant, self.session, self.tick, self.snapshot = variant, session, tick, snapshot
        self.last_quote = None
        self.closed = False
        self.received_decisions = len(pending)

    def add_decisions(self, decisions):
        if self.closed:
            raise ValueError('Native stream closed')
        for d in decisions:
            if d.get('variant') != self.variant or d.get('status') != 'candidate':
                continue
            self.received_decisions += 1
            if self.received_decisions > 1500:
                raise ValueError('Decision bound exceeded')
            if self.last_quote and utc(d['decision_at']) <= utc(self.last_quote['available_at']):
                self.strategy.events.append({'reason':'DECISION_DELIVERED_AFTER_SIM_CLOCK','decision_at':d['decision_at']})
                continue
            # Only append future decisions; already processed entries stay stable.
            if self.pending and utc(d['decision_at']) < utc(self.pending[-1]['decision_at']):
                raise ValueError('Regressing decision delivery')
            self.pending.append(d)

    def push(self, quotes):
        if self.closed or not quotes or len(quotes)>250000:
            raise ValueError('Invalid native stream batch')
        previous = self.last_quote
        for q in quotes:
            if (not all(number(q[k]) and q[k]>0 and abs(q[k]*4-round(q[k]*4))<1e-6 for k in ('bid','ask'))
                    or q['bid']>q['ask'] or trading_day(utc(q['available_at'])) != self.session):
                raise ValueError('Invalid quote or session boundary')
            if previous:
                at, before = utc(q['available_at']), utc(previous['available_at'])
                if at < before:
                    raise ValueError('Regressing quote availability')
                if at == before and (q['bid'],q['ask']) != (previous['bid'],previous['ask']):
                    raise ValueError('Distinct-price quote availability tie requires separate validation')
            previous = q
        self.engine.add_data([self.tick(q) for q in quotes])
        self.engine.run(streaming=True)
        self.engine.clear_data()
        self.last_quote = dict(quotes[-1])

    def close(self):
        if not self.closed:
            try:
                self.engine.end()
            finally:
                self.closed = True
                self.engine.dispose()

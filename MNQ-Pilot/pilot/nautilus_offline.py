"""Isolated NautilusTrader v1 OHLC plumbing experiment for one dated MNQ contract.

This module has no broker adapter, live node, market-data client or production
strategy import. Candle replay is only an approximation of execution.
"""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from importlib.metadata import PackageNotFoundError, version
import json
from pathlib import Path
import re

from .domain import trading_day
from .learned_data import load_dataset, sha256_file, utc, write_json


NAUTILUS_VERSION = "1.231.0"
POLICY_VERSION = "fixed-one-round-trip-v1"
MNQ_TICK = Decimal("0.25")
MNQ_POINT_VALUE = Decimal("2")
CONTRACT = re.compile(r"^(?:CON\.F\.US\.MNQ\.([HMUZ]\d{2})|MNQ([HMUZ]\d{2})\.GLBX)$")


def _utc_ns(value: str) -> int:
    parsed = utc(value)
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    delta = parsed - epoch
    return ((delta.days * 86400 + delta.seconds) * 1_000_000 + delta.microseconds) * 1000


def _decimal(value: object, name: str) -> Decimal:
    try:
        result = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{name} must be a finite nonnegative decimal") from exc
    if not result.is_finite() or result < 0:
        raise ValueError(f"{name} must be a finite nonnegative decimal")
    return result


@dataclass(frozen=True)
class OfflineConfig:
    hold_bars: int = 2
    commission_per_side: Decimal = Decimal("0")
    slippage_ticks: int = 0

    def __post_init__(self) -> None:
        if type(self.hold_bars) is not int or not 1 <= self.hold_bars <= 100:
            raise ValueError("hold_bars must be an integer in 1..100")
        commission = _decimal(self.commission_per_side, "commission_per_side")
        if commission != commission.quantize(Decimal("0.01")):
            raise ValueError("commission_per_side must have USD cent precision")
        object.__setattr__(self, "commission_per_side", commission)
        if type(self.slippage_ticks) is not int or not 0 <= self.slippage_ticks <= 100:
            raise ValueError("slippage_ticks must be an integer in 0..100")


def simulation_symbol(contract_id: str) -> str:
    """Map only an explicitly dated MNQ identifier into an isolated SIM venue."""
    match = CONTRACT.fullmatch(contract_id)
    if match is None:
        raise ValueError("A dated MNQ contract_id is required; continuous symbols are excluded")
    return "MNQ" + (match.group(1) or match.group(2))


def _source_hashes() -> dict[str, str]:
    source_dir = Path(__file__).resolve().parent
    return {f"pilot/{name}": sha256_file(source_dir / name)
            for name in ("nautilus_offline.py", "learned_data.py", "domain.py")}


def _validate_replay_coverage(dataset: dict) -> str:
    """A fixed bar-count hold is meaningful only within one continuous session."""
    interval = timedelta(seconds=60)
    prior_start = None
    session = None
    for row in dataset["bars"]:
        start = utc(row["timestamp"])
        available = utc(row["available_at"])
        if prior_start is not None and start - prior_start != interval:
            raise ValueError("Offline prototype requires contiguous one-minute bars; gap or overlap found")
        bar_session = trading_day(start)
        if session is None:
            session = bar_session
        if (bar_session != session or trading_day(start + interval) != session
                or trading_day(available) != session):
            raise ValueError("Offline prototype cannot replay across a futures trading-day boundary")
        prior_start = start
    return session


class PlumbingPolicy:
    """One entry request, then one exit request after held completed bars."""

    def __init__(self, hold_bars: int) -> None:
        self.hold_bars = hold_bars
        self.bars_seen = 0
        self.held_bars = 0
        self.entry_requested = False
        self.entry_filled = False
        self.exit_requested = False
        self.exit_filled = False

    def on_fill(self, side: str) -> None:
        if side == "BUY" and self.entry_requested and not self.entry_filled:
            self.entry_filled = True
        elif side == "SELL" and self.exit_requested and not self.exit_filled:
            self.exit_filled = True

    def on_bar(self) -> str | None:
        self.bars_seen += 1
        if not self.entry_requested:
            self.entry_requested = True
            return "BUY"
        if self.entry_filled and not self.exit_requested:
            self.held_bars += 1
            if self.held_bars >= self.hold_bars:
                self.exit_requested = True
                return "SELL"
        return None


def _report(frame) -> list[dict]:
    # Nautilus v1 returns pandas DataFrames with identifying index columns.
    return json.loads(frame.reset_index().to_json(orient="records", date_format="iso"))


def _native_backend(dataset: dict, config: OfflineConfig, symbol: str) -> dict:
    try:
        installed = version("nautilus_trader")
    except PackageNotFoundError as exc:
        raise RuntimeError("Offline prototype requires nautilus_trader==1.231.0 in .venv-learned") from exc
    if installed != NAUTILUS_VERSION:
        raise RuntimeError(f"Expected nautilus_trader=={NAUTILUS_VERSION}; found {installed}")

    # All Nautilus imports remain inside this offline-only boundary.
    from nautilus_trader.backtest.engine import BacktestEngine
    from nautilus_trader.backtest.models.fee import PerContractFeeModel
    from nautilus_trader.backtest.models.latency import LatencyModel
    from nautilus_trader.common.config import LoggingConfig
    from nautilus_trader.config import BacktestEngineConfig
    from nautilus_trader.model.data import Bar, BarType
    from nautilus_trader.model.enums import AccountType, AssetClass, BookType, OmsType, OrderSide
    from nautilus_trader.model.identifiers import InstrumentId, Symbol, Venue
    from nautilus_trader.model.instruments.futures_contract import FuturesContract
    from nautilus_trader.model.objects import Currency, Money, Price, Quantity
    from nautilus_trader.trading.strategy import Strategy

    venue = Venue("SIM")
    instrument_id = InstrumentId.from_str(f"{symbol}.SIM")
    bar_type = BarType.from_str(f"{symbol}.SIM-1-MINUTE-LAST-EXTERNAL")
    usd = Currency.from_str("USD")
    rows = dataset["bars"]
    last_ns = _utc_ns(rows[-1]["available_at"])
    # These two dates are simulation sentinels, not verified exchange lifecycle data.
    instrument = FuturesContract(
        instrument_id=instrument_id,
        raw_symbol=Symbol(symbol),
        asset_class=AssetClass.INDEX,
        currency=usd,
        price_precision=2,
        price_increment=Price.from_str("0.25"),
        multiplier=Quantity.from_int(2),
        lot_size=Quantity.from_int(1),
        underlying="MNQ",
        activation_ns=0,
        expiration_ns=last_ns + 86_400_000_000_000,
        ts_event=0,
        ts_init=0,
    )
    bars = [Bar(
        bar_type=bar_type,
        open=Price.from_str(f"{Decimal(str(row['open'])):.2f}"),
        high=Price.from_str(f"{Decimal(str(row['high'])):.2f}"),
        low=Price.from_str(f"{Decimal(str(row['low'])):.2f}"),
        close=Price.from_str(f"{Decimal(str(row['close'])):.2f}"),
        volume=Quantity.from_int(int(row["volume"])),
        ts_event=_utc_ns(row["timestamp"]),
        ts_init=_utc_ns(row["available_at"]),
    ) for row in rows]

    class FixedPlumbingStrategy(Strategy):
        def __init__(self) -> None:
            super().__init__()
            self.policy = PlumbingPolicy(config.hold_bars)
            self.requests: list[dict] = []
            self.fill_events: list[dict] = []

        def on_start(self) -> None:
            self.subscribe_bars(bar_type)

        def on_bar(self, bar: Bar) -> None:
            action = self.policy.on_bar()
            if action is None:
                return
            side = OrderSide.BUY if action == "BUY" else OrderSide.SELL
            order = self.order_factory.market(
                instrument_id=instrument_id,
                order_side=side,
                quantity=Quantity.from_int(1),
            )
            self.requests.append({"side": action, "decision_available_ns": bar.ts_init,
                                  "bar_event_ns": bar.ts_event, "order_id": str(order.client_order_id)})
            self.submit_order(order)

        def on_order_filled(self, event) -> None:
            side = "BUY" if event.order_side == OrderSide.BUY else "SELL"
            self.policy.on_fill(side)
            self.fill_events.append({"side": side, "ts_event_ns": event.ts_event,
                                     "price": str(event.last_px), "quantity": str(event.last_qty),
                                     "order_id": str(event.client_order_id)})

    engine = BacktestEngine(BacktestEngineConfig(logging=LoggingConfig(log_level="ERROR")))
    try:
        engine.add_venue(
            venue=venue, oms_type=OmsType.NETTING, account_type=AccountType.MARGIN,
            starting_balances=[Money(100_000, usd)], base_currency=usd,
            book_type=BookType.L1_MBP, bar_execution=True,
            queue_position=False,
            fee_model=PerContractFeeModel(commission=Money(config.commission_per_side, usd)),
            # An order made at a bar callback cannot match that already completed bar.
            latency_model=LatencyModel(base_latency_nanos=1, insert_latency_nanos=0),
        )
        engine.add_instrument(instrument)
        engine.add_data(bars)
        strategy = FixedPlumbingStrategy()
        engine.add_strategy(strategy)
        engine.run()
        cache = engine.cache
        open_positions = cache.positions_open(instrument_id=instrument_id)
        open_orders = cache.orders_open(instrument_id=instrument_id)
        orders = _report(engine.trader.generate_orders_report())
        fills = _report(engine.trader.generate_order_fills_report())
        positions = _report(engine.trader.generate_positions_report())
        account = _report(engine.trader.generate_account_report(venue=venue))
        return {
            "engine": "NautilusTrader BacktestEngine",
            "engine_version": installed,
            "instrument_id": str(instrument_id),
            "source_contract_id": dataset["contract_id"],
            "instrument_terms": {"tick_size_points": "0.25", "point_value_usd": "2",
                                 "multiplier": "2", "quantity": 1,
                                 "activation_expiration": "simulation_sentinels_not_exchange_verified"},
            "bar_timing": [{"event_ns": bar.ts_event, "available_ns": bar.ts_init} for bar in bars],
            "policy": {"version": POLICY_VERSION, "hold_bars": config.hold_bars,
                       "requests": strategy.requests, "fill_events": strategy.fill_events,
                       "entry_filled": strategy.policy.entry_filled,
                       "exit_filled": strategy.policy.exit_filled},
            "open_position_count": len(open_positions),
            "open_order_count": len(open_orders),
            "position_state": (
                "flat_verified_by_cache" if strategy.policy.entry_filled and strategy.policy.exit_filled
                and not open_positions and not open_orders else
                "no_filled_entry" if not strategy.policy.entry_filled and not open_positions
                and not open_orders else "open_or_unresolved"
            ),
            "reports": {"orders": orders, "order_fills": fills, "positions": positions,
                        "account": account},
            "engine_result_summary": engine.get_result().summary,
        }
    finally:
        engine.dispose()


def run_offline(input_path: str | Path, output_dir: str | Path,
                config: OfflineConfig = OfflineConfig(), *, backend=None) -> Path:
    """Validate, run a fresh engine, and preserve a new evidence directory."""
    input_path = Path(input_path)
    output_dir = Path(output_dir)
    input_digest = sha256_file(input_path)
    dataset = load_dataset(input_path)
    if sha256_file(input_path) != input_digest:
        raise ValueError("Input dataset changed during validation")
    symbol = simulation_symbol(dataset["contract_id"])
    if dataset["interval_seconds"] != 60:
        raise ValueError("Only completed 60-second bars are supported")
    if not dataset["bars"]:
        raise ValueError("At least one completed bar is required")
    trading_day_label = _validate_replay_coverage(dataset)
    source_hashes = _source_hashes()
    output_dir.mkdir(parents=True, exist_ok=False)
    manifest = {
        "schema_version": 1, "status": "started", "scope": "offline_research_only",
        "source_status": dataset["source_status"], "source": dataset.get("source"),
        "source_contract_id": dataset["contract_id"], "simulation_instrument_id": f"{symbol}.SIM",
        "input_sha256": input_digest, "input_path": str(input_path.resolve()),
        "input_bars": len(dataset["bars"]), "engine_pin": NAUTILUS_VERSION,
        "futures_trading_day": trading_day_label,
        "source_code_sha256": source_hashes,
        "policy_version": POLICY_VERSION,
        "config": {"hold_bars": config.hold_bars,
                   "commission_per_side_usd": str(config.commission_per_side),
                   "slippage_ticks_per_side": config.slippage_ticks,
                   "latency_nanos_native": 1,
                   "starting_balance_usd_simulated": "100000"},
        "cost_semantics": {"commission": "native PerContractFeeModel, per fill per one contract",
                           "slippage": "external sensitivity only; never modifies Nautilus fills/account"},
        "limitations": ["OHLC bars do not reveal intrabar trade sequence, spread, quote or depth",
                        "bar price path is replayed at recorded availability, including delayed receipts",
                        "bar execution uses synthetic L1 updates and cannot establish queue position",
                        "fixed simulation balance and placeholder instrument lifecycle are not an account model",
                        "simulation is not broker/Practice certification or strategy edge evidence"],
        "promotion_approved": False, "execution_approved": False,
    }
    write_json(output_dir / "manifest.json", manifest)
    try:
        result = (backend or _native_backend)(dataset, config, symbol)
        if sha256_file(input_path) != input_digest:
            raise RuntimeError("Input dataset changed during replay")
        if _source_hashes() != source_hashes:
            raise RuntimeError("Offline source code changed during replay")
        # Verify timing and state before a result can be labeled complete.
        requests = result["policy"]["requests"]
        fills = result["policy"]["fill_events"]
        available_times = {_utc_ns(row["available_at"]) for row in dataset["bars"]}
        if any(request["decision_available_ns"] not in available_times for request in requests):
            raise RuntimeError("A decision did not use a completed input bar")
        for fill in fills:
            request = next((item for item in requests if item["order_id"] == fill["order_id"]), None)
            if (request is None or fill["ts_event_ns"] <= request["decision_available_ns"]
                    or fill["ts_event_ns"] not in available_times):
                raise RuntimeError("A fill did not wait for subsequent completed-bar data")
        result["external_slippage_sensitivity"] = _slippage_scenario(fills, result, config)
        write_json(output_dir / "result.json", result)
        write_json(output_dir / "status.json", {
            "status": "completed", "result": "result.json",
            "input_sha256": input_digest,
            "manifest_sha256": sha256_file(output_dir / "manifest.json"),
            "result_sha256": sha256_file(output_dir / "result.json"),
        })
    except Exception as exc:
        result_path = output_dir / "result.json"
        write_json(output_dir / "status.json", {
            "status": "failed", "error_type": type(exc).__name__, "error": str(exc),
            "input_sha256": input_digest,
            "manifest_sha256": sha256_file(output_dir / "manifest.json"),
            "result_sha256": sha256_file(result_path) if result_path.exists() else None,
        })
        raise
    return output_dir


def _slippage_scenario(fills: list[dict], result: dict, config: OfflineConfig) -> dict:
    """Cost sensitivity is separate from the native engine's fill/account reports."""
    scenario = {"basis": "external_to_engine", "ticks_each_side": config.slippage_ticks,
                "round_trip_extra_usd": None, "net_usd": None}
    if (len(fills) != 2 or [fill["side"] for fill in fills] != ["BUY", "SELL"]
            or result["position_state"] != "flat_verified_by_cache"):
        return scenario
    if any(Decimal(fill["quantity"]) != 1 for fill in fills):
        return scenario
    raw = (Decimal(fills[1]["price"]) - Decimal(fills[0]["price"])) * MNQ_POINT_VALUE
    extra = 2 * config.slippage_ticks * MNQ_TICK * MNQ_POINT_VALUE
    scenario["round_trip_extra_usd"] = str(extra)
    scenario["net_usd"] = str(raw - 2 * config.commission_per_side - extra)
    return scenario


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline Nautilus MNQ OHLC plumbing prototype")
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path, help="New evidence directory")
    parser.add_argument("--hold-bars", type=int, default=2)
    parser.add_argument("--commission-per-side", default="0")
    parser.add_argument("--slippage-ticks", type=int, default=0)
    args = parser.parse_args(argv)
    config = OfflineConfig(args.hold_bars, args.commission_per_side, args.slippage_ticks)
    run_offline(args.input, args.output, config)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

from datetime import datetime, timedelta, timezone

import pytest

from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.signal_approved import SignalApprovedEvent
from app.events.trade_closed import TradeClosedEvent
from app.events.trade_opened import TradeOpenedEvent
from app.exchanges.mock_exchange import MockExchange
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.models.candle import Candle
from app.models.enums import CryptoPair, PositionSide, SignalType
from app.models.signal import Signal
from app.models.timestamp import Timeframe
from app.risk.state import RiskState
from app.trading.levels import build_trade_plan
from app.trading.manager import TradeManager
from app.trading.plan import quantity_for_risk


def make_candle(
    *,
    index: int,
    open_: float,
    high: float,
    low: float,
    close: float,
    symbol: CryptoPair = CryptoPair.BTCUSDT,
) -> Candle:
    open_time = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=4 * index)
    return Candle(
        symbol=symbol,
        timeframe=Timeframe.HOUR_4,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=1_000,
        open_time=open_time,
        close_time=open_time + timedelta(hours=4),
    )


def support_bounce_candles() -> list[Candle]:
    return [
        make_candle(index=0, open_=110, high=112, low=109, close=111),
        make_candle(index=1, open_=111, high=113, low=110, close=112),
        make_candle(index=2, open_=112, high=112, low=100, close=101),
        make_candle(index=3, open_=101, high=108, low=101, close=107),
        make_candle(index=4, open_=107, high=111, low=106, close=110),
        make_candle(index=5, open_=110, high=111, low=104, close=105),
        make_candle(index=6, open_=100.2, high=103, low=99.8, close=102.5),
    ]


def test_quantity_for_risk():
    assert quantity_for_risk(5.0, 100.0, 99.0) == 5.0
    assert quantity_for_risk(5.0, 100.0, 100.0) is None


def test_build_long_trade_plan_uses_sweep_stop_and_rr_target():
    plan = build_trade_plan(SignalType.BUY, support_bounce_candles(), risk_amount=5.0)

    assert plan is not None
    assert plan.position_side == PositionSide.LONG
    assert plan.entry_price == 102.5
    assert plan.stop_loss < 100.0
    assert plan.take_profit >= plan.entry_price + 2 * (plan.entry_price - plan.stop_loss)
    assert plan.quantity == pytest.approx(5.0 / (plan.entry_price - plan.stop_loss))


def test_build_short_trade_plan():
    candles = [
        make_candle(index=0, open_=90, high=92, low=89, close=91),
        make_candle(index=1, open_=91, high=93, low=90, close=92),
        make_candle(index=2, open_=92, high=100, low=91, close=99),
        make_candle(index=3, open_=99, high=99, low=94, close=95),
        make_candle(index=4, open_=95, high=97, low=93, close=94),
        make_candle(index=5, open_=94, high=96, low=92, close=93),
        make_candle(index=6, open_=99.5, high=100.2, low=97, close=97.5),
    ]
    plan = build_trade_plan(SignalType.SELL, candles, risk_amount=5.0)

    assert plan is not None
    assert plan.position_side == PositionSide.SHORT
    assert plan.stop_loss > 100.0
    assert plan.take_profit <= plan.entry_price - 2 * (plan.stop_loss - plan.entry_price)


@pytest.mark.asyncio
async def test_manager_opens_trade_on_approved_signal():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.HOUR_4, RSIIndicator(14))
    risk_state = RiskState.from_capital(10_000)
    exchange = MockExchange(starting_balance=10_000)
    manager = TradeManager(
        event_bus,
        exchange,
        engine,
        risk_state,
        execution_timeframe=Timeframe.HOUR_4,
    )

    candles = support_bounce_candles()
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.HOUR_4)].extend(candles)

    opened: list[TradeOpenedEvent] = []

    async def capture(event: TradeOpenedEvent) -> None:
        opened.append(event)

    event_bus.subscribe(TradeOpenedEvent, capture)

    signal = Signal(
        symbol=CryptoPair.BTCUSDT,
        timeframe=Timeframe.HOUR_4,
        signal=SignalType.BUY,
        timestamp=candles[-1].close_time,
        reason="test",
    )
    await event_bus.publish(
        SignalApprovedEvent(
            signal=signal,
            risk_amount=5.0,
            leverage=3,
            reason="risk checks passed",
        )
    )

    assert len(opened) == 1
    assert CryptoPair.BTCUSDT in manager.positions
    assert CryptoPair.BTCUSDT in risk_state.open_symbols
    assert opened[0].position.stop_loss < opened[0].position.entry_price


@pytest.mark.asyncio
async def test_manager_notifies_on_rejected_order():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    risk_state = RiskState.from_capital(10_000)
    exchange = MockExchange(starting_balance=10_000)
    # No market price and disable set_market_price so order rejects.
    exchange.set_market_price = lambda symbol, price: None  # type: ignore[method-assign]
    TradeManager(
        event_bus,
        exchange,
        engine,
        risk_state,
        execution_timeframe=Timeframe.HOUR_4,
    )

    candles = support_bounce_candles()
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.HOUR_4)].extend(candles)

    signal = Signal(
        symbol=CryptoPair.BTCUSDT,
        timeframe=Timeframe.HOUR_4,
        signal=SignalType.BUY,
        timestamp=candles[-1].close_time,
        reason="test",
    )
    await event_bus.publish(
        SignalApprovedEvent(
            signal=signal,
            risk_amount=5.0,
            leverage=3,
            reason="risk checks passed",
        )
    )

    assert risk_state.open_positions == 0


@pytest.mark.asyncio
async def test_manager_closes_long_on_take_profit():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    risk_state = RiskState.from_capital(10_000)
    exchange = MockExchange(starting_balance=10_000)
    manager = TradeManager(
        event_bus,
        exchange,
        engine,
        risk_state,
        execution_timeframe=Timeframe.HOUR_4,
    )

    candles = support_bounce_candles()
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.HOUR_4)].extend(candles)

    closed: list[TradeClosedEvent] = []

    async def capture(event: TradeClosedEvent) -> None:
        closed.append(event)

    event_bus.subscribe(TradeClosedEvent, capture)

    await event_bus.publish(
        SignalApprovedEvent(
            signal=Signal(
                symbol=CryptoPair.BTCUSDT,
                timeframe=Timeframe.HOUR_4,
                signal=SignalType.BUY,
                timestamp=candles[-1].close_time,
                reason="test",
            ),
            risk_amount=5.0,
            leverage=3,
            reason="risk checks passed",
        )
    )
    position = manager.positions[CryptoPair.BTCUSDT]

    tp_candle = make_candle(
        index=7,
        open_=position.entry_price,
        high=position.take_profit + 1,
        low=position.entry_price - 0.1,
        close=position.take_profit,
    )
    await event_bus.publish(CandleClosedEvent(candle=tp_candle))

    assert closed
    assert closed[0].reason == "take_profit"
    assert closed[0].pnl > 0
    assert risk_state.open_positions == 0
    assert CryptoPair.BTCUSDT not in manager.positions

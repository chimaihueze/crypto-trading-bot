"""End-to-end mock stack: strategy → risk gate → trade manager → mock exchange."""

from datetime import datetime, timedelta, timezone

import pytest

from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.events.trade_closed import TradeClosedEvent
from app.events.trade_opened import TradeOpenedEvent
from app.exchanges.mock_exchange import MockExchange
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.models.candle import Candle
from app.models.enums import CryptoPair, OrderStatus, PositionSide
from app.models.indicator_snapshot import IndicatorSnapshot
from app.models.timestamp import Timeframe
from app.risk.gate import RiskGate
from app.risk.state import RiskState
from app.strategy.sr_rsi import SupportResistanceRSIStrategy
from app.trading.manager import TradeManager


def make_candle(
    *,
    index: int,
    open_: float,
    high: float,
    low: float,
    close: float,
    timeframe: Timeframe = Timeframe.HOUR_4,
    hours: int = 4,
) -> Candle:
    open_time = datetime(2026, 1, 5, 10, 0, tzinfo=timezone.utc) + timedelta(hours=hours * index)
    return Candle(
        symbol=CryptoPair.BTCUSDT,
        timeframe=timeframe,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=1_000,
        open_time=open_time,
        close_time=open_time + timedelta(hours=hours),
    )


def month_double_bottom() -> list[Candle]:
    return [
        make_candle(
            index=0, open_=110, high=115, low=100, close=112, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=1, open_=112, high=120, low=108, close=118, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=2, open_=118, high=122, low=100.2, close=105, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=3, open_=105, high=110, low=102, close=108, timeframe=Timeframe.MONTH_1, hours=720
        ),
    ]


def week_near_support() -> list[Candle]:
    return [
        make_candle(
            index=0, open_=110, high=112, low=100.1, close=108, timeframe=Timeframe.WEEK_1, hours=168
        ),
        make_candle(
            index=1, open_=108, high=111, low=101, close=109, timeframe=Timeframe.WEEK_1, hours=168
        ),
    ]


def trigger_support_touch() -> list[Candle]:
    return [
        make_candle(index=0, open_=105, high=106, low=104, close=105),
        make_candle(index=1, open_=100.5, high=103, low=99.8, close=102.0),
    ]


def setup_snapshots(timestamp: datetime) -> dict[Timeframe, IndicatorSnapshot]:
    return {
        timeframe: IndicatorSnapshot(
            symbol=CryptoPair.BTCUSDT,
            timeframe=timeframe,
            timestamp=timestamp,
            values={"rsi_14": rsi},
        )
        for timeframe, rsi in (
            (Timeframe.MONTH_1, 40.0),
            (Timeframe.WEEK_1, 42.0),
            (Timeframe.DAY_1, 25.0),
            (Timeframe.HOUR_4, 28.0),
        )
    }


@pytest.mark.asyncio
async def test_mock_stack_opens_and_closes_trade_from_strategy_signal():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.HOUR_4, RSIIndicator(14))

    risk_state = RiskState.from_capital(10_000)
    exchange = MockExchange(starting_balance=10_000)

    SupportResistanceRSIStrategy(event_bus, engine)
    RiskGate(event_bus, risk_state)
    manager = TradeManager(
        event_bus,
        exchange,
        engine,
        risk_state,
        execution_timeframe=Timeframe.HOUR_4,
    )

    opened: list[TradeOpenedEvent] = []
    closed: list[TradeClosedEvent] = []

    async def on_opened(event: TradeOpenedEvent) -> None:
        opened.append(event)

    async def on_closed(event: TradeClosedEvent) -> None:
        closed.append(event)

    event_bus.subscribe(TradeOpenedEvent, on_opened)
    event_bus.subscribe(TradeClosedEvent, on_closed)

    trigger = trigger_support_touch()
    snapshots = setup_snapshots(trigger[-1].close_time)
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.HOUR_4)].extend(trigger)
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.MONTH_1)].extend(month_double_bottom())
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.WEEK_1)].extend(week_near_support())
    engine._snapshots.update(
        {(CryptoPair.BTCUSDT, timeframe): snapshot for timeframe, snapshot in snapshots.items()}
    )

    await event_bus.publish(
        IndicatorUpdatedEvent(snapshot=snapshots[Timeframe.HOUR_4])
    )

    assert len(opened) == 1
    position = opened[0].position
    assert position.side == PositionSide.LONG
    assert position.symbol == CryptoPair.BTCUSDT
    assert CryptoPair.BTCUSDT in risk_state.open_symbols

    filled = await exchange.get_order_by_status(OrderStatus.FILLED)
    assert len(filled) == 1
    assert filled[0].executed_price == position.entry_price

    tp_candle = make_candle(
        index=2,
        open_=position.entry_price,
        high=position.take_profit + 1,
        low=position.entry_price - 0.1,
        close=position.take_profit,
    )
    await event_bus.publish(CandleClosedEvent(candle=tp_candle))

    assert len(closed) == 1
    assert closed[0].reason == "take_profit"
    assert closed[0].pnl > 0
    assert risk_state.open_positions == 0
    assert manager.positions == {}

from datetime import datetime, timedelta, timezone

import pytest

from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.indicators.ema import EMAIndicator
from app.indicators.rsi import RSIIndicator
from app.indicators.engine import IndicatorEngine
from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


def make_candle(
    *,
    index: int,
    close: float,
    symbol: CryptoPair = CryptoPair.BTCUSDT,
    timeframe: Timeframe = Timeframe.MIN_15,
) -> Candle:
    open_time = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(minutes=15 * index)
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open=close,
        high=close * 1.001,
        low=close * 0.999,
        close=close,
        volume=1_000.0 + index,
        open_time=open_time,
        close_time=open_time + timedelta(minutes=15),
    )


@pytest.mark.asyncio
async def test_engine_publishes_indicator_updated_event():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.MIN_15, EMAIndicator(5))
    engine.register(CryptoPair.BTCUSDT, Timeframe.MIN_15, RSIIndicator(5))

    received: list[IndicatorUpdatedEvent] = []

    async def capture(event: IndicatorUpdatedEvent) -> None:
        received.append(event)

    event_bus.subscribe(IndicatorUpdatedEvent, capture)

    for index in range(10):
        candle = make_candle(index=index, close=100.0 + index)
        await event_bus.publish(CandleClosedEvent(candle=candle))

    assert len(received) == 10

    snapshot = engine.get_snapshot(CryptoPair.BTCUSDT, Timeframe.MIN_15)
    assert snapshot is not None
    assert "ema_5" in snapshot.values
    assert "rsi_5" in snapshot.values
    assert snapshot.values["ema_5"] is not None
    assert snapshot.values["rsi_5"] is not None
    assert received[-1].snapshot.values == snapshot.values


@pytest.mark.asyncio
async def test_engine_skips_unregistered_symbol_timeframe():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.MIN_15, EMAIndicator(5))

    received: list[IndicatorUpdatedEvent] = []

    async def capture(event: IndicatorUpdatedEvent) -> None:
        received.append(event)

    event_bus.subscribe(IndicatorUpdatedEvent, capture)

    await event_bus.publish(
        CandleClosedEvent(
            candle=make_candle(
                index=0,
                close=100.0,
                symbol=CryptoPair.ETHUSDT,
            )
        )
    )

    assert received == []
    assert engine.get_snapshot(CryptoPair.ETHUSDT, Timeframe.MIN_15) is None


@pytest.mark.asyncio
async def test_engine_returns_none_values_during_warmup():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.MIN_15, EMAIndicator(20))

    received: list[IndicatorUpdatedEvent] = []

    async def capture(event: IndicatorUpdatedEvent) -> None:
        received.append(event)

    event_bus.subscribe(IndicatorUpdatedEvent, capture)

    await event_bus.publish(
        CandleClosedEvent(candle=make_candle(index=0, close=100.0))
    )

    assert len(received) == 1
    assert received[0].snapshot.values["ema_20"] is None

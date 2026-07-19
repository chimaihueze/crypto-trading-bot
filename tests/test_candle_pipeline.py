import pytest

from app.core.universe import STRATEGY_TIMEFRAMES, TRADED_PAIRS
from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.market_data.mock_provider import MockMarketDataProvider
from app.market_data.pipeline import publish_closed_candles
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


@pytest.mark.asyncio
async def test_publish_closed_candles_covers_symbols_and_timeframes():
    event_bus = EventBus()
    received: list[CandleClosedEvent] = []

    async def capture(event: CandleClosedEvent) -> None:
        received.append(event)

    event_bus.subscribe(CandleClosedEvent, capture)

    symbols = [CryptoPair.BTCUSDT, CryptoPair.BNBUSDT]
    timeframes = [Timeframe.DAY_1, Timeframe.HOUR_4]
    published = await publish_closed_candles(
        MockMarketDataProvider(candle_count=3),
        event_bus,
        symbols,
        timeframes,
    )

    assert published == 3 * len(symbols) * len(timeframes)
    assert len(received) == published
    assert {(event.candle.symbol, event.candle.timeframe) for event in received} == {
        (CryptoPair.BTCUSDT, Timeframe.DAY_1),
        (CryptoPair.BTCUSDT, Timeframe.HOUR_4),
        (CryptoPair.BNBUSDT, Timeframe.DAY_1),
        (CryptoPair.BNBUSDT, Timeframe.HOUR_4),
    }


@pytest.mark.asyncio
async def test_publish_closed_candles_is_chronologically_ordered():
    event_bus = EventBus()
    received: list[CandleClosedEvent] = []

    async def capture(event: CandleClosedEvent) -> None:
        received.append(event)

    event_bus.subscribe(CandleClosedEvent, capture)

    await publish_closed_candles(
        MockMarketDataProvider(candle_count=3),
        event_bus,
        [CryptoPair.ETHUSDT],
        [Timeframe.DAY_1, Timeframe.HOUR_4],
    )

    close_times = [event.candle.close_time for event in received]
    assert close_times == sorted(close_times)


@pytest.mark.asyncio
async def test_historical_candles_cover_traded_universe():
    provider = MockMarketDataProvider(candle_count=2)

    for symbol in TRADED_PAIRS:
        for timeframe in STRATEGY_TIMEFRAMES:
            candles = await provider.get_historical_candles(symbol, timeframe)
            assert len(candles) == 2
            assert candles[0].symbol == symbol
            assert candles[0].timeframe == timeframe

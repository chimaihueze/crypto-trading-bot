import asyncio

from loguru import logger

from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.indicators.ema import EMAIndicator
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.market_data.mock_provider import MockMarketDataProvider
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


async def on_indicator_updated(event: IndicatorUpdatedEvent) -> None:
    snapshot = event.snapshot
    logger.info(
        "indicators updated | {} {} @ {} -> {}",
        snapshot.symbol,
        snapshot.timeframe.value,
        snapshot.timestamp.isoformat(),
        snapshot.values,
    )


async def main() -> None:
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    timeframe = Timeframe.MIN_15
    symbols = [CryptoPair.BTCUSDT, CryptoPair.ETHUSDT]

    for symbol in symbols:
        engine.register(symbol, timeframe, EMAIndicator(20))
        engine.register(symbol, timeframe, EMAIndicator(50))
        engine.register(symbol, timeframe, RSIIndicator(14))

    event_bus.subscribe(IndicatorUpdatedEvent, on_indicator_updated)

    provider = MockMarketDataProvider(candle_count=60)
    async for candle in provider.stream_candles(symbols, timeframe):
        await event_bus.publish(CandleClosedEvent(candle=candle))

    for symbol in symbols:
        snapshot = engine.get_snapshot(symbol, timeframe)
        if snapshot is not None:
            logger.info("final snapshot {}: {}", symbol, snapshot.values)


if __name__ == "__main__":
    asyncio.run(main())

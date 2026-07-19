import asyncio

from loguru import logger

from app.core.universe import STRATEGY_TIMEFRAMES, TRADED_PAIRS
from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.indicators.ema import EMAIndicator
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.market_data.mock_provider import MockMarketDataProvider
from app.market_data.pipeline import publish_closed_candles
from app.models.timestamp import Timeframe


async def on_indicator_updated(event: IndicatorUpdatedEvent) -> None:
    snapshot = event.snapshot
    logger.info(
        "indicators updated | {} {} @ {} -> {}",
        snapshot.symbol.value,
        snapshot.timeframe.value,
        snapshot.timestamp.isoformat(),
        snapshot.values,
    )


def register_strategy_indicators(engine: IndicatorEngine) -> None:
    for symbol in TRADED_PAIRS:
        for timeframe in STRATEGY_TIMEFRAMES:
            engine.register(symbol, timeframe, RSIIndicator(14))
            if timeframe == Timeframe.HOUR_4:
                engine.register(symbol, timeframe, EMAIndicator(20))
                engine.register(symbol, timeframe, EMAIndicator(50))


async def main() -> None:
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    register_strategy_indicators(engine)
    event_bus.subscribe(IndicatorUpdatedEvent, on_indicator_updated)

    published = await publish_closed_candles(
        MockMarketDataProvider(),
        event_bus,
        TRADED_PAIRS,
        STRATEGY_TIMEFRAMES,
    )

    logger.info(
        "published {} candles across {} pairs x {} timeframes",
        published,
        len(TRADED_PAIRS),
        len(STRATEGY_TIMEFRAMES),
    )

    for symbol in TRADED_PAIRS:
        for timeframe in STRATEGY_TIMEFRAMES:
            snapshot = engine.get_snapshot(symbol, timeframe)
            if snapshot is not None:
                logger.info(
                    "final snapshot {} {}: {}",
                    symbol.value,
                    timeframe.value,
                    snapshot.values,
                )


if __name__ == "__main__":
    asyncio.run(main())

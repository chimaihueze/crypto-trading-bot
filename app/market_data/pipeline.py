from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.market_data.provider import MarketDataProvider
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


async def publish_closed_candles(
    provider: MarketDataProvider,
    event_bus: EventBus,
    symbols: list[CryptoPair],
    timeframes: list[Timeframe],
) -> int:
    candles = []
    for symbol in symbols:
        for timeframe in timeframes:
            candles.extend(
                await provider.get_historical_candles(symbol, timeframe)
            )

    candles.sort(
        key=lambda candle: (
            candle.close_time,
            candle.symbol.value,
            candle.timeframe.value,
        )
    )

    for candle in candles:
        await event_bus.publish(CandleClosedEvent(candle=candle))

    return len(candles)

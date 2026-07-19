from collections.abc import AsyncIterator
from datetime import datetime, timezone

from app.market_data.constants import (
    BASE_PRICES,
    DEFAULT_CANDLE_COUNTS,
    TIMEFRAME_DELTAS,
)
from app.market_data.provider import MarketDataProvider
from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


class MockMarketDataProvider(MarketDataProvider):
    def __init__(self, candle_count: int | None = None):
        self._candle_count = candle_count

    async def get_historical_candles(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
        limit: int | None = None,
    ) -> list[Candle]:
        count = limit or self._candle_count or DEFAULT_CANDLE_COUNTS[timeframe]
        return self._generate_candles(symbol, timeframe, count)

    async def stream_candles(
        self,
        symbols: list[CryptoPair],
        timeframe: Timeframe,
    ) -> AsyncIterator[Candle]:
        for symbol in symbols:
            for candle in await self.get_historical_candles(symbol, timeframe):
                yield candle

    def _generate_candles(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
        count: int,
    ) -> list[Candle]:
        delta = TIMEFRAME_DELTAS[timeframe]
        base_price = BASE_PRICES[symbol]
        end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        start = end - (delta * count)

        candles: list[Candle] = []
        price = base_price

        for index in range(count):
            open_time = start + (delta * index)
            close_time = open_time + delta
            drift = 1.0 + (((index % 7) - 3) * 0.001)
            open_price = price
            close_price = price * drift
            high = max(open_price, close_price) * 1.001
            low = min(open_price, close_price) * 0.999
            volume = 1_000.0 + (index * 10)

            candles.append(
                Candle(
                    symbol=symbol,
                    timeframe=timeframe,
                    open=open_price,
                    high=high,
                    low=low,
                    close=close_price,
                    volume=volume,
                    open_time=open_time,
                    close_time=close_time,
                )
            )
            price = close_price

        return candles

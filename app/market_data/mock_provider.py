from collections.abc import AsyncIterator
from datetime import datetime, timedelta, timezone

from app.market_data.provider import MarketDataProvider
from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe

_TIMEFRAME_DELTAS = {
    Timeframe.MIN_1: timedelta(minutes=1),
    Timeframe.MIN_5: timedelta(minutes=5),
    Timeframe.MIN_15: timedelta(minutes=15),
    Timeframe.HOUR_1: timedelta(hours=1),
    Timeframe.HOUR_4: timedelta(hours=4),
    Timeframe.DAY_1: timedelta(days=1),
    Timeframe.WEEK_1: timedelta(weeks=1),
    Timeframe.MONTH_1: timedelta(days=30),
}

_BASE_PRICES = {
    CryptoPair.BTCUSDT: 100_000.0,
    CryptoPair.ETHUSDT: 3_500.0,
}


class MockMarketDataProvider(MarketDataProvider):
    def __init__(self, candle_count: int = 60):
        self._candle_count = candle_count

    async def get_latest_candle(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
    ) -> Candle:
        candles = self._generate_candles(symbol, timeframe)
        return candles[-1]

    async def stream_candles(
        self,
        symbols: list[CryptoPair],
        timeframe: Timeframe,
    ) -> AsyncIterator[Candle]:
        for symbol in symbols:
            for candle in self._generate_candles(symbol, timeframe):
                yield candle

    def _generate_candles(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
    ) -> list[Candle]:
        delta = _TIMEFRAME_DELTAS[timeframe]
        base_price = _BASE_PRICES.get(symbol, 100.0)
        end = datetime.now(timezone.utc).replace(second=0, microsecond=0)
        start = end - (delta * self._candle_count)

        candles: list[Candle] = []
        price = base_price

        for index in range(self._candle_count):
            open_time = start + (delta * index)
            close_time = open_time + delta
            # Deterministic drift so indicators produce stable test values.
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

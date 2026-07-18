from datetime import datetime, timezone

from app.market_data.provider import MarketDataProvider
from app.models.candle import Candle
from app.models.enums import CryptoPair


class MockMarketDataProvider(MarketDataProvider):

    async def get_latest_candle(self, symbol: CryptoPair, timeframe: str) -> Candle:
        return Candle(
            symbol=symbol,
            timeframe=timeframe,

            open=100000,
            high=101000,
            low=99500,
            close=100500,

            volume=1200,

            open_time=datetime.now(timezone.utc),
            close_time=datetime.now(timezone.utc)
        )

    async def stream_candles(self, symbols: list[CryptoPair], timeframe: str):

        for symbol in symbols:
            yield await self.get_latest_candle(symbol=symbol, timeframe=timeframe)
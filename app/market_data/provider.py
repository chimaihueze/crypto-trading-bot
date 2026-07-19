from abc import ABC, abstractmethod
from collections.abc import AsyncIterator

from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


class MarketDataProvider(ABC):

    @abstractmethod
    async def get_latest_candle(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
    ) -> Candle:
        pass

    @abstractmethod
    def stream_candles(
        self,
        symbols: list[CryptoPair],
        timeframe: Timeframe,
    ) -> AsyncIterator[Candle]:
        pass

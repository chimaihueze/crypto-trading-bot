from abc import ABC

from app.models.candle import Candle
from app.models.enums import CryptoPair


class MarketDataProvider(ABC):

    async def get_latest_candle(self, symbol: CryptoPair, timeframe: str) -> Candle:
        """ To Be Implemented """
        pass

    async def stream_candles(self, symbols: list[CryptoPair], timeframe: str):
        """ To Be Implemented """
        pass
import asyncio
from collections.abc import AsyncIterator
from datetime import datetime, timezone

import ccxt.async_support as ccxt

from app.exchanges.symbols import to_ccxt_symbol
from app.market_data.constants import TIMEFRAME_DELTAS
from app.market_data.provider import MarketDataProvider
from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


class BinanceMarketDataProvider(MarketDataProvider):
    def __init__(
        self,
        *,
        api_key: str = "",
        secret: str = "",
        testnet: bool = True,
        default_type: str = "future",
        poll_seconds: float = 5.0,
        client: ccxt.binance | None = None,
    ):
        self._owns_client = client is None
        options: dict = {
            "enableRateLimit": True,
            "options": {"defaultType": default_type},
        }
        if api_key and secret:
            options["apiKey"] = api_key
            options["secret"] = secret
        self._client = client or ccxt.binance(options)
        if testnet and self._owns_client:
            self._client.set_sandbox_mode(True)
        self._poll_seconds = poll_seconds

    async def close(self) -> None:
        if self._owns_client:
            await self._client.close()

    async def get_historical_candles(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
        limit: int | None = None,
    ) -> list[Candle]:
        rows = await self._client.fetch_ohlcv(
            to_ccxt_symbol(symbol),
            timeframe=timeframe.value,
            limit=limit or 500,
        )
        return [self._to_candle(symbol, timeframe, row) for row in rows]

    async def stream_candles(
        self,
        symbols: list[CryptoPair],
        timeframe: Timeframe,
    ) -> AsyncIterator[Candle]:
        last_closed: dict[CryptoPair, datetime] = {}
        while True:
            for symbol in symbols:
                candles = await self.get_historical_candles(symbol, timeframe, limit=3)
                if len(candles) < 2:
                    continue
                closed = candles[-2]
                previous = last_closed.get(symbol)
                if previous is None or closed.close_time > previous:
                    last_closed[symbol] = closed.close_time
                    yield closed
            await asyncio.sleep(self._poll_seconds)

    def _to_candle(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
        row: list,
    ) -> Candle:
        open_ms, open_, high, low, close, volume = row
        open_time = datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
        close_time = open_time + TIMEFRAME_DELTAS[timeframe]
        return Candle(
            symbol=symbol,
            timeframe=timeframe,
            open=float(open_),
            high=float(high),
            low=float(low),
            close=float(close),
            volume=float(volume),
            open_time=open_time,
            close_time=close_time,
        )

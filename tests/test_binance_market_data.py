from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from app.market_data.binance_provider import BinanceMarketDataProvider
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


@pytest.mark.asyncio
async def test_get_historical_candles_maps_ohlcv():
    client = MagicMock()
    client.fetch_ohlcv = AsyncMock(
        return_value=[
            [1_700_000_000_000, 100.0, 110.0, 90.0, 105.0, 12.5],
        ]
    )
    client.close = AsyncMock()
    provider = BinanceMarketDataProvider(client=client, testnet=True)

    candles = await provider.get_historical_candles(
        CryptoPair.ETHUSDT,
        Timeframe.HOUR_4,
        limit=1,
    )

    assert len(candles) == 1
    candle = candles[0]
    assert candle.symbol == CryptoPair.ETHUSDT
    assert candle.timeframe == Timeframe.HOUR_4
    assert candle.open == 100.0
    assert candle.high == 110.0
    assert candle.low == 90.0
    assert candle.close == 105.0
    assert candle.volume == 12.5
    assert candle.open_time == datetime.fromtimestamp(
        1_700_000_000,
        tz=timezone.utc,
    )
    client.fetch_ohlcv.assert_awaited_once_with("ETH/USDT", timeframe="4h", limit=1)

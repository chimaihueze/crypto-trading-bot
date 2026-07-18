import asyncio
import datetime

from app.exchanges.mock_exchange import MockExchange
from app.market_data.mock_provider import MockMarketDataProvider
from app.models.enums import OrderSide, OrderType, CryptoPair
from app.models.order import Order


async def main():
    
    exchange = MockExchange(
        starting_balance=1000
    )

    exchange.set_market_price(
        CryptoPair.BTCUSDT, 100000
    )

    order = Order(
        symbol=CryptoPair.BTCUSDT,
        side=OrderSide.BUY,
        order_type=OrderType.MARKET,
        quantity=0.01,
        created_at=datetime.datetime.now(datetime.UTC)
    )

    result = await exchange.place_order(order)

    print(result)

    provider = MockMarketDataProvider()

    async for candle in provider.stream_candles([CryptoPair.BTCUSDT, CryptoPair.ETHUSDT], "15m"):
        print(candle)


if __name__ == "__main__":
    asyncio.run(main())

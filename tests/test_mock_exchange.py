import datetime
from datetime import timezone

import pytest

from app.exchanges.mock_exchange import MockExchange
from app.models.enums import OrderSide, OrderType, OrderStatus, CryptoPair
from app.models.order import Order


@pytest.fixture
def exchange() -> MockExchange:
    return MockExchange()


def make_order(
    *,
    order_type: OrderType,
    quantity: float = 1,
    requested_price: float | None = None,
) -> Order:
    return Order(
        symbol=CryptoPair.BTCUSDT,
        side=OrderSide.BUY,
        order_type=order_type,
        quantity=quantity,
        requested_price=requested_price,
        created_at=datetime.datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_market_order_is_filled(exchange: MockExchange):
    exchange.set_market_price(symbol=CryptoPair.BTCUSDT, price=100000)

    result = await exchange.place_order(
        order=make_order(order_type=OrderType.MARKET, quantity=0.01)
    )

    assert result.order.status == OrderStatus.FILLED
    assert result.order.executed_price == 100000
    assert result.order.executed_price != 200000


@pytest.mark.asyncio
async def test_market_order_without_price_is_rejected(exchange: MockExchange):
    result = await exchange.place_order(
        make_order(
            order_type=OrderType.MARKET,
            quantity=1,
            requested_price=99000,
        )
    )

    assert result.order.status == OrderStatus.REJECTED


@pytest.mark.asyncio
async def test_limit_order_stays_pending(exchange: MockExchange):
    result = await exchange.place_order(
        make_order(
            order_type=OrderType.LIMIT,
            quantity=1,
            requested_price=99000,
        )
    )

    assert result.order.status == OrderStatus.PENDING


@pytest.mark.asyncio
async def test_cancel_order(exchange: MockExchange):
    placed = await exchange.place_order(
        make_order(
            order_type=OrderType.LIMIT,
            quantity=1,
            requested_price=99000,
        )
    )
    assert placed.order.id is not None
    cancelled = await exchange.cancel_order(placed.order.id)

    assert cancelled.status == OrderStatus.CANCELLED


@pytest.mark.asyncio
async def test_open_orders(exchange: MockExchange):
    placed = await exchange.place_order(
        make_order(
            order_type=OrderType.LIMIT,
            quantity=1,
            requested_price=99000
        )
    )

    assert placed.order.id is not None
    orders = await exchange.get_open_orders()
    assert len(orders) == 1
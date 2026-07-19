from datetime import datetime, timezone
from unittest.mock import AsyncMock, MagicMock

import ccxt
import pytest

from app.exchanges.binance import BinanceExchange
from app.exchanges.symbols import from_ccxt_symbol, to_ccxt_symbol
from app.models.enums import CryptoPair, OrderSide, OrderStatus, OrderType
from app.models.order import Order


def test_symbol_mapping():
    assert to_ccxt_symbol(CryptoPair.BTCUSDT) == "BTC/USDT"
    assert from_ccxt_symbol("BTC/USDT") == CryptoPair.BTCUSDT
    assert from_ccxt_symbol("ETH/USDT:USDT") == CryptoPair.ETHUSDT


def _client() -> MagicMock:
    client = MagicMock()
    client.fetch_balance = AsyncMock(
        return_value={"USDT": {"free": 1000.0, "used": 0.0, "total": 1000.0}}
    )
    client.create_order = AsyncMock()
    client.cancel_order = AsyncMock()
    client.fetch_order = AsyncMock()
    client.fetch_open_orders = AsyncMock(return_value=[])
    client.fetch_orders = AsyncMock(return_value=[])
    client.close = AsyncMock()
    return client


def make_order(*, order_type: OrderType = OrderType.MARKET) -> Order:
    return Order(
        symbol=CryptoPair.BTCUSDT,
        side=OrderSide.BUY,
        order_type=order_type,
        quantity=0.01,
        requested_price=50_000 if order_type == OrderType.LIMIT else None,
        created_at=datetime.now(timezone.utc),
    )


@pytest.mark.asyncio
async def test_get_balance():
    client = _client()
    exchange = BinanceExchange("key", "secret", testnet=True, client=client)

    assert await exchange.get_balance() == 1000.0


@pytest.mark.asyncio
async def test_place_market_order_success():
    client = _client()
    client.create_order.return_value = {
        "id": "abc123",
        "symbol": "BTC/USDT:USDT",
        "side": "buy",
        "type": "market",
        "status": "closed",
        "amount": 0.01,
        "average": 65000.0,
        "price": 65000.0,
        "timestamp": 1_700_000_000_000,
        "lastTradeTimestamp": 1_700_000_000_500,
    }
    exchange = BinanceExchange("key", "secret", client=client)

    result = await exchange.place_order(make_order())

    assert result.success is True
    assert result.order.id == "abc123"
    assert result.order.status == OrderStatus.FILLED
    assert result.order.executed_price == 65000.0
    client.create_order.assert_awaited_once()


@pytest.mark.asyncio
async def test_place_order_maps_exchange_errors_to_rejection():
    client = _client()
    client.create_order.side_effect = ccxt.InsufficientFunds("no funds")
    exchange = BinanceExchange("key", "secret", client=client)

    result = await exchange.place_order(make_order())

    assert result.success is False
    assert result.order.status == OrderStatus.REJECTED
    assert "no funds" in (result.message or "")


@pytest.mark.asyncio
async def test_cancel_and_fetch_order_use_cached_symbol():
    client = _client()
    client.create_order.return_value = {
        "id": "ord-1",
        "symbol": "BTC/USDT",
        "side": "buy",
        "type": "limit",
        "status": "open",
        "amount": 0.01,
        "price": 50_000,
        "timestamp": 1_700_000_000_000,
    }
    client.cancel_order.return_value = {
        "id": "ord-1",
        "symbol": "BTC/USDT",
        "side": "buy",
        "type": "limit",
        "status": "canceled",
        "amount": 0.01,
        "price": 50_000,
        "timestamp": 1_700_000_000_000,
    }
    exchange = BinanceExchange("key", "secret", client=client)

    placed = await exchange.place_order(make_order(order_type=OrderType.LIMIT))
    cancelled = await exchange.cancel_order(placed.order.id)

    assert cancelled.status == OrderStatus.CANCELLED
    client.cancel_order.assert_awaited_with("ord-1", "BTC/USDT")

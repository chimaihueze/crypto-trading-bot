import datetime
import uuid

from app.exchanges.exchange import Exchange
from app.models.enums import OrderStatus, OrderType
from app.models.order import Order


class MockExchange(Exchange):
    def __init__(self, starting_balance: float = 1000.0):
        self._balance = starting_balance
        self._orders: dict[str, Order] = {}
        self._open_orders: dict[str, Order] = {}
        self._filled_orders: dict[str, Order] = {}
        self._cancelled_orders: dict[str, Order] = {}
        self._market_prices: dict[str, float] = {}


    async def get_balance(self) -> float:
        return self._balance


    async def place_order(self, order: Order) -> Order:
        
        order.id = str(uuid.uuid4())

        self._orders[str(order.id)] = order

        if order.order_type == OrderType.MARKET:
            return await self._fill_market_order(order)

        if order.order_type == OrderType.LIMIT:
            return order

        order.status = OrderStatus.REJECTED

        return order


    async def cancel_order(self, order_id: str) -> Order:
        order = self._orders.get(order_id)

        if order is None:
            raise ValueError("Order does not exist")

        if order.status == OrderStatus.FILLED:
            raise ValueError("Cannot cancel filled order")
        order.status = OrderStatus.CANCELLED
        return order


    async def get_order(self, order_id: str) -> Order:
        order = self._orders.get(order_id)

        if order is None:
            raise ValueError("Order does not exist")

        return order


    async def get_open_orders(self) -> list[Order]:
        return [
            order
            for order in self._orders.values()
            if order.status == OrderStatus.PENDING
        ]


    async def _fill_market_order(self, order: Order) -> Order:
        price = self._market_prices.get(order.symbol)
        if price is None:
            order.status = OrderStatus.REJECTED
            return order

        order.executed_price = price
        order.status = OrderStatus.FILLED
        order.filled_at = datetime.datetime.now(datetime.UTC)

        return order

    async def set_market_price(self, symbol: str, price: float):
        self._market_prices[symbol] = price

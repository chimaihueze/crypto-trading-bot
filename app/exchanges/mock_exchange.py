import uuid

from app.exchanges.exchange import Exchange
from app.models.enums import OrderStatus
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
        order.status = OrderStatus.PENDING
        self._orders[str(order.id)] = order
        return order

    async def cancel_order(self, order_id: str) -> Order:
        order = self._orders[order_id]
        order.status = OrderStatus.CANCELLED
        return order

    async def get_order(self, order_id: str) -> Order:
        order = self._orders.get(order_id)

        if order is None:
            raise ValueError("Order does not exist")

        return order




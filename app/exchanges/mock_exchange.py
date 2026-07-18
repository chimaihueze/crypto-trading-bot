import datetime
import uuid

from app.exchanges.exchange import Exchange
from app.models.enums import OrderStatus, OrderType
from app.models.exceptions import OrderAlreadyFilledError, OrderNotFoundError
from app.models.order import Order
from app.models.results import OrderExecutionResult


class MockExchange(Exchange):
    def __init__(self, starting_balance: float = 1000.0):
        self._balance = starting_balance
        self._orders: dict[str, Order] = {}
        self._market_prices: dict[str, float] = {}


    async def get_balance(self) -> float:
        return self._balance


    async def place_order(self, order: Order) -> OrderExecutionResult:
        
        order.id = str(uuid.uuid4())

        self._orders[str(order.id)] = order

        if order.order_type == OrderType.MARKET:
            return self._fill_market_order(order)

        if order.order_type == OrderType.LIMIT:
            order.status = OrderStatus.PENDING
            return OrderExecutionResult(
                success=True,
                order=order
            )

        order.status = OrderStatus.REJECTED

        return OrderExecutionResult(
            success=False,
            order=order,
            message="unsupported order type"
        )


    async def cancel_order(self, order_id: str) -> Order:
        order = self._orders.get(order_id)

        if order is None:
            raise OrderNotFoundError("Order does not exist")

        if order.status == OrderStatus.FILLED:
            raise OrderAlreadyFilledError("Cannot cancel filled order")
        order.status = OrderStatus.CANCELLED
        return order


    async def get_order(self, order_id: str) -> Order:
        return self._get_order_or_raise(order_id)


    def get_open_orders(self) -> list[Order]:
        return [
            order
            for order in self._orders.values()
            if order.status == OrderStatus.PENDING
        ]

    async def get_order_by_status(self, status: OrderStatus) -> list[Order]:
        return [
            order
            for order in self._orders.values()
            if order.status == status
        ]


    def set_market_price(self, symbol: str, price: float):
        self._market_prices[symbol] = price


    def _fill_market_order(self, order: Order) -> OrderExecutionResult:
        price = self._market_prices.get(order.symbol)
        if price is None:
            order.status = OrderStatus.REJECTED

            return OrderExecutionResult(
                success=False,
                order=order,
                message=f"No market price available for {order.symbol}",
            )

        order.executed_price = price
        order.status = OrderStatus.FILLED
        order.filled_at = datetime.datetime.now(datetime.UTC)

        return OrderExecutionResult(
            success=True,
            order=order,
        )

    def _get_order_or_raise(self, order_id: str,) -> Order:

        order = self._orders.get(order_id)

        if order is None:
            raise OrderNotFoundError(
                f"Order {order_id} not found"
            )

        return order

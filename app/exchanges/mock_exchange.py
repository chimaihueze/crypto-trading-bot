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
        
        MockExchange._validate_order(order)

        self._store_order(order)

        result = await self._execute_order(order)

        return result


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


    async def get_open_orders(self) -> list[Order]:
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


    @staticmethod
    def _validate_order(order: Order)  -> None:
        if order.quantity <= 0:
            raise ValueError("Quantity must be greater than zero")

        if not order.symbol:
            raise ValueError("Symbol is required")

        if (
            order.order_type == OrderType.LIMIT
            and order.requested_price is None
        ):
            raise ValueError("Limit orders require a price")


    def _store_order(self, order: Order) -> None:
        order.id = str(uuid.uuid4())

        self._orders[order.id] = order


    async def _execute_order(self, order: Order) -> OrderExecutionResult:
        if order.order_type == OrderType.MARKET:
            return self._fill_market_order(order)

        if order.order_type == OrderType.LIMIT:
            return OrderExecutionResult(
                success=True,
                order=order,
                message="Limit order accepted"
            )

        order.status = OrderStatus.REJECTED

        return OrderExecutionResult(
            success=False,
            order=order,
            message="Unsupported order type"
        )
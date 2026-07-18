
from abc import ABC, abstractmethod

from app.models.enums import OrderStatus
from app.models.order import Order
from app.models.results import OrderExecutionResult


class Exchange(ABC):
    
    @abstractmethod
    async def get_balance(self) -> float:
        pass
    
    @abstractmethod
    async def place_order(self, order: Order) -> OrderExecutionResult:
        pass

    @abstractmethod
    async def cancel_order(self, order_id) -> Order:
        pass

    @abstractmethod
    async def get_order(self, order_id) -> Order:
        pass

    @abstractmethod
    async def get_open_orders(self) -> list[Order]:
        pass

    @abstractmethod
    async def get_order_by_status(self, status: OrderStatus) -> list[Order]:
        pass

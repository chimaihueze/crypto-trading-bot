from pydantic import BaseModel

from app.models.order import Order


class OrderExecutionResult(BaseModel):
    success: bool
    order: Order
    message: str | None = None
    fee: float = 0.0
    slippage: float = 0.0
    exchange_order_id: str | None = None
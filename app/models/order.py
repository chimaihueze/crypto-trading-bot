

from datetime import datetime
from typing import Optional

from pydantic import BaseModel

from app.models.enums import OrderSide, OrderStatus, OrderType, CryptoPair


class Order(BaseModel):
    id: Optional[str] = None
    symbol: CryptoPair
    side: OrderSide
    order_type: OrderType
    quantity: float
    requested_price: Optional[float] = None
    executed_price: Optional[float] = None
    status: OrderStatus = OrderStatus.PENDING
    created_at: datetime
    filled_at: Optional[datetime] = None
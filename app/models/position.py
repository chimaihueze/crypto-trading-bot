
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import PositionSide


class Position(BaseModel):
    symbol: str
    side: PositionSide
    quantity: float
    entry_price: float
    stop_loss: float
    take_profit: float
    leverage: int
    opened_at: datetime

from datetime import datetime

from pydantic import BaseModel

from app.models.enums import PositionSide


class Trade(BaseModel):
    symbol: str
    side: PositionSide
    entry_point: float
    exit_price: float
    quantity: float
    pnl: float
    opened_at: datetime
    closed_at: datetime
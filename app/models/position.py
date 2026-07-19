from datetime import datetime

from pydantic import BaseModel

from app.models.enums import CryptoPair, PositionSide


class Position(BaseModel):
    symbol: CryptoPair
    side: PositionSide
    quantity: float
    entry_price: float
    stop_loss: float
    take_profit: float
    leverage: int
    opened_at: datetime

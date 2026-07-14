
from datetime import datetime

from pydantic import BaseModel


class Candle(BaseModel):
    symbol: str

    timeframe: str

    open: float
    high: float
    low: float
    close: float

    volume: float

    open_time: datetime
    close_time: datetime
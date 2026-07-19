
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


class Candle(BaseModel):
    symbol: CryptoPair

    timeframe: Timeframe

    open: float
    high: float
    low: float
    close: float

    volume: float

    open_time: datetime
    close_time: datetime
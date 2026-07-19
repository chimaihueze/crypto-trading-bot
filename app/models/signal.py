from datetime import datetime

from pydantic import BaseModel

from app.models.enums import CryptoPair, SignalType
from app.models.timestamp import Timeframe


class Signal(BaseModel):
    symbol: CryptoPair
    timeframe: Timeframe
    signal: SignalType
    timestamp: datetime
    reason: str
    structure_level: float | None = None

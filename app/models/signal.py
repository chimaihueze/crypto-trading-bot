
from datetime import datetime

from pydantic import BaseModel

from app.models.enums import SignalType


class Signal(BaseModel):
    symbol: str
    timeframe: str
    signal: SignalType
    timestamp: datetime
    reason: str
from dataclasses import dataclass
from datetime import datetime

from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe


@dataclass
class IndicatorSnapshot:
    symbol: CryptoPair
    timeframe: Timeframe
    timestamp: datetime
    values: dict[str, float | None]

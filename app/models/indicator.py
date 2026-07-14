
from pydantic import BaseModel


class IndicatorSnapshot(BaseModel):
    ema20: float
    ema50: float
    ema200: float

    rsi: float
    atr: float

    volume_sma: float
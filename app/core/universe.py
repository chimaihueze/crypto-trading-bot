from app.core.config import settings
from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe

TRADED_PAIRS: list[CryptoPair] = [
    CryptoPair.BTCUSDT,
    CryptoPair.ETHUSDT,
    CryptoPair.BNBUSDT,
    CryptoPair.TAOUSDT,
    CryptoPair.XMRUSDT,
    CryptoPair.BCHUSDT,
]

PERMISSION_TIMEFRAME = Timeframe(settings.permission_timeframe)
TRIGGER_TIMEFRAME = Timeframe(settings.trigger_timeframe)
EXECUTION_TIMEFRAME = Timeframe(settings.execution_timeframe)

_STRATEGY_TIMEFRAMES: list[Timeframe] = [
    Timeframe.MONTH_1,
    Timeframe.WEEK_1,
    PERMISSION_TIMEFRAME,
    TRIGGER_TIMEFRAME,
    EXECUTION_TIMEFRAME,
]
STRATEGY_TIMEFRAMES: list[Timeframe] = list(dict.fromkeys(_STRATEGY_TIMEFRAMES))

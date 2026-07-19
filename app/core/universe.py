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

# Higher-timeframe structure + 4h execution context from the strategy spec.
STRATEGY_TIMEFRAMES: list[Timeframe] = [
    Timeframe.MONTH_1,
    Timeframe.WEEK_1,
    Timeframe.DAY_1,
    Timeframe.HOUR_4,
]

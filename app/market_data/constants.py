from datetime import timedelta

from app.models.enums import CryptoPair
from app.models.timestamp import Timeframe

TIMEFRAME_DELTAS = {
    Timeframe.MIN_1: timedelta(minutes=1),
    Timeframe.MIN_5: timedelta(minutes=5),
    Timeframe.MIN_15: timedelta(minutes=15),
    Timeframe.HOUR_1: timedelta(hours=1),
    Timeframe.HOUR_4: timedelta(hours=4),
    Timeframe.DAY_1: timedelta(days=1),
    Timeframe.WEEK_1: timedelta(weeks=1),
    Timeframe.MONTH_1: timedelta(days=30),
}

DEFAULT_CANDLE_COUNTS = {
    Timeframe.MIN_1: 60,
    Timeframe.MIN_5: 60,
    Timeframe.MIN_15: 60,
    Timeframe.HOUR_1: 120,
    Timeframe.HOUR_4: 180,
    Timeframe.DAY_1: 180,
    Timeframe.WEEK_1: 104,
    Timeframe.MONTH_1: 36,
}

BASE_PRICES = {
    CryptoPair.BTCUSDT: 100_000.0,
    CryptoPair.ETHUSDT: 3_500.0,
    CryptoPair.BNBUSDT: 600.0,
    CryptoPair.TAOUSDT: 350.0,
    CryptoPair.XMRUSDT: 160.0,
    CryptoPair.BCHUSDT: 400.0,
}

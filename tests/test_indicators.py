import pandas as pd

from app.indicators.ema import EMAIndicator
from app.indicators.rsi import RSIIndicator


def test_ema_adds_named_column():
    df = pd.DataFrame({"close": [float(i) for i in range(1, 21)]})
    result = EMAIndicator(period=5).calculate(df)

    assert "ema_5" in result.columns
    assert pd.notna(result["ema_5"].iloc[-1])


def test_rsi_adds_named_column():
    closes = [100.0 + ((i % 5) - 2) for i in range(30)]
    df = pd.DataFrame({"close": closes})
    result = RSIIndicator(period=14).calculate(df)

    assert "rsi_14" in result.columns
    assert pd.notna(result["rsi_14"].iloc[-1])

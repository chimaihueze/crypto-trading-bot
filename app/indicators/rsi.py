import pandas as pd
import pandas_ta_classic as ta

from app.indicators.base import Indicator


class RSIIndicator(Indicator):

    def __init__(
        self,
        period: int = 14,
    ):
        self.period = period


    @property
    def name(self) -> str:

        return f"rsi_{self.period}"


    def calculate(
        self,
        df: pd.DataFrame,
    ) -> pd.DataFrame:

        df[self.name] = ta.rsi(
            close=df["close"],
            length=self.period,
        )

        return df
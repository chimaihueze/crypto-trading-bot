import pandas as pd
import pandas_ta_classic as ta

from app.indicators.base import Indicator


class EMAIndicator(Indicator):

    def __init__(
        self,
        period: int,
    ):
        self.period = period


    @property
    def name(self) -> str:

        return f"ema_{self.period}"


    def calculate(
        self,
        df: pd.DataFrame,
    ) -> pd.DataFrame:

        df[self.name] = ta.ema(
            close=df["close"],
            length=self.period,
        )

        return df
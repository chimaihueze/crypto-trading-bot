from abc import ABC, abstractmethod

import pandas as pd


class Indicator(ABC):

    @property
    @abstractmethod
    def name(self) -> str:
        pass


    @abstractmethod
    def calculate(self, df: pd.DataFrame,) -> pd.DataFrame:
        pass
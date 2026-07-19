from collections import defaultdict, deque
from collections.abc import Sequence

import pandas as pd

from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.indicators.base import Indicator
from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.indicator_snapshot import IndicatorSnapshot
from app.models.timestamp import Timeframe


class IndicatorEngine:
    def __init__(self, event_bus: EventBus, max_candles: int = 500):
        self._event_bus = event_bus
        self._max_candles = max_candles
        self._candles: dict[tuple[CryptoPair, Timeframe], deque[Candle]] = defaultdict(
            lambda: deque(maxlen=max_candles)
        )
        self._indicators: dict[tuple[CryptoPair, Timeframe], list[Indicator]] = defaultdict(
            list
        )
        self._snapshots: dict[tuple[CryptoPair, Timeframe], IndicatorSnapshot] = {}
        self._event_bus.subscribe(CandleClosedEvent, self.on_candle_closed)

    def register(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
        indicator: Indicator,
    ) -> None:
        key = (symbol, timeframe)
        self._indicators[key].append(indicator)

    def get_snapshot(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
    ) -> IndicatorSnapshot | None:
        return self._snapshots.get((symbol, timeframe))

    def get_candles(
        self,
        symbol: CryptoPair,
        timeframe: Timeframe,
    ) -> list[Candle]:
        return list(self._candles.get((symbol, timeframe), []))

    async def on_candle_closed(self, event: CandleClosedEvent) -> None:
        candle = event.candle
        key = (candle.symbol, candle.timeframe)
        indicators = self._indicators.get(key)
        if not indicators:
            return

        self._candles[key].append(candle)
        df = self._to_dataframe(self._candles[key])

        for indicator in indicators:
            df = indicator.calculate(df)

        values = {
            indicator.name: self._latest_value(df, indicator.name)
            for indicator in indicators
        }
        snapshot = IndicatorSnapshot(
            symbol=candle.symbol,
            timeframe=candle.timeframe,
            timestamp=candle.close_time,
            values=values,
        )
        self._snapshots[key] = snapshot
        await self._event_bus.publish(IndicatorUpdatedEvent(snapshot=snapshot))

    @staticmethod
    def _to_dataframe(candles: Sequence[Candle]) -> pd.DataFrame:
        return pd.DataFrame(
            [
                {
                    "open": candle.open,
                    "high": candle.high,
                    "low": candle.low,
                    "close": candle.close,
                    "volume": candle.volume,
                    "open_time": candle.open_time,
                    "close_time": candle.close_time,
                }
                for candle in candles
            ]
        )

    @staticmethod
    def _latest_value(df: pd.DataFrame, column: str) -> float | None:
        if column not in df.columns or df.empty:
            return None

        value = df[column].iloc[-1]
        if pd.isna(value):
            return None

        return float(value)

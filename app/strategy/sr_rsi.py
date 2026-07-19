from collections.abc import Mapping, Sequence

from app.core.universe import STRATEGY_TIMEFRAMES
from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.events.signal_generated import SignalGeneratedEvent
from app.indicators.engine import IndicatorEngine
from app.models.candle import Candle
from app.models.enums import CryptoPair, SignalType
from app.models.indicator_snapshot import IndicatorSnapshot
from app.models.signal import Signal
from app.models.timestamp import Timeframe
from app.strategy.swings import (
    nearest_level_at_or_above,
    nearest_level_at_or_below,
    near_level,
    swing_highs,
    swing_lows,
)

RSI_KEY = "rsi_14"
HIGHER_TIMEFRAMES = (
    Timeframe.MONTH_1,
    Timeframe.WEEK_1,
    Timeframe.DAY_1,
)


def mtf_rsi_bias(snapshots: Mapping[Timeframe, IndicatorSnapshot]) -> SignalType | None:
    values: list[float] = []
    for timeframe in (*HIGHER_TIMEFRAMES, Timeframe.HOUR_4):
        snapshot = snapshots.get(timeframe)
        if snapshot is None:
            return None
        rsi = snapshot.values.get(RSI_KEY)
        if rsi is None:
            return None
        values.append(rsi)

    month_rsi, week_rsi, day_rsi, hour_rsi = values
    htf_bullish = month_rsi >= 50 and week_rsi >= 50 and day_rsi >= 50
    htf_bearish = month_rsi <= 50 and week_rsi <= 50 and day_rsi <= 50

    # Higher-TF bias must agree; 4h must not already be exhausted.
    if htf_bullish and hour_rsi < 70:
        return SignalType.BUY
    if htf_bearish and hour_rsi > 30:
        return SignalType.SELL
    return None


def confirmed_at_structure(
    candles: Sequence[Candle],
    bias: SignalType,
    tolerance: float = 0.005,
) -> tuple[bool, str]:
    if len(candles) < 5:
        return False, "insufficient candles for structure"

    candle = candles[-1]
    supports = swing_lows(candles)
    resistances = swing_highs(candles)

    if bias == SignalType.BUY:
        support = nearest_level_at_or_below(candle.close, supports)
        if support is None:
            return False, "no support level"
        touched = near_level(candle.low, support, tolerance) or candle.low <= support
        bullish_close = candle.close > candle.open
        if touched and bullish_close:
            return True, f"bullish close confirmed at support {support:.4f}"
        return False, "no bullish support confirmation"

    resistance = nearest_level_at_or_above(candle.close, resistances)
    if resistance is None:
        return False, "no resistance level"
    touched = near_level(candle.high, resistance, tolerance) or candle.high >= resistance
    bearish_close = candle.close < candle.open
    if touched and bearish_close:
        return True, f"bearish close confirmed at resistance {resistance:.4f}"
    return False, "no bearish resistance confirmation"


def evaluate_signal(
    symbol: CryptoPair,
    snapshots: Mapping[Timeframe, IndicatorSnapshot],
    candles: Sequence[Candle],
    *,
    execution_timeframe: Timeframe = Timeframe.HOUR_4,
    tolerance: float = 0.005,
) -> Signal | None:
    bias = mtf_rsi_bias(snapshots)
    if bias is None:
        return None

    confirmed, reason = confirmed_at_structure(candles, bias, tolerance=tolerance)
    if not confirmed:
        return None

    candle = candles[-1]
    rsi_parts = [
        f"{timeframe.value} RSI={snapshots[timeframe].values[RSI_KEY]:.1f}"
        for timeframe in STRATEGY_TIMEFRAMES
        if timeframe in snapshots and snapshots[timeframe].values.get(RSI_KEY) is not None
    ]
    return Signal(
        symbol=symbol,
        timeframe=execution_timeframe,
        signal=bias,
        timestamp=candle.close_time,
        reason=f"{reason}; MTF RSI aligned ({', '.join(rsi_parts)})",
    )


class SupportResistanceRSIStrategy:
    """Absolute rules only: MTF RSI alignment + confirmed swing S/R on candle close."""

    def __init__(
        self,
        event_bus: EventBus,
        indicator_engine: IndicatorEngine,
        *,
        execution_timeframe: Timeframe = Timeframe.HOUR_4,
        zone_tolerance: float = 0.005,
    ):
        self._event_bus = event_bus
        self._engine = indicator_engine
        self._execution_timeframe = execution_timeframe
        self._zone_tolerance = zone_tolerance
        self._event_bus.subscribe(IndicatorUpdatedEvent, self.on_indicator_updated)

    async def on_indicator_updated(self, event: IndicatorUpdatedEvent) -> None:
        snapshot = event.snapshot
        if snapshot.timeframe != self._execution_timeframe:
            return

        signal = self.evaluate(snapshot.symbol)
        if signal is None:
            return

        await self._event_bus.publish(SignalGeneratedEvent(signal=signal))

    def evaluate(self, symbol: CryptoPair) -> Signal | None:
        snapshots = {
            timeframe: snapshot
            for timeframe in STRATEGY_TIMEFRAMES
            if (snapshot := self._engine.get_snapshot(symbol, timeframe)) is not None
        }
        candles = self._engine.get_candles(symbol, self._execution_timeframe)
        return evaluate_signal(
            symbol,
            snapshots,
            candles,
            execution_timeframe=self._execution_timeframe,
            tolerance=self._zone_tolerance,
        )

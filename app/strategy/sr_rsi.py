from collections.abc import Mapping, Sequence

from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.events.signal_generated import SignalGeneratedEvent
from app.indicators.engine import IndicatorEngine
from app.models.candle import Candle
from app.models.enums import CryptoPair, SignalType
from app.models.indicator_snapshot import IndicatorSnapshot
from app.models.signal import Signal
from app.models.timestamp import Timeframe
from app.strategy.wick_levels import (
    multi_touch_resistances,
    multi_touch_supports,
    nearest_structure_level,
)

RSI_KEY = "rsi_14"
STRUCTURE_TIMEFRAMES = (Timeframe.MONTH_1, Timeframe.WEEK_1)
PERMISSION_TIMEFRAME = Timeframe.DAY_1
DEFAULT_TRIGGER_TIMEFRAME = Timeframe.HOUR_4

# Client + accepted industry defaults
RSI_OVERSOLD = 30.0
RSI_OVERBOUGHT = 70.0
RSI_CONSOLIDATION_LOW = 35.0
RSI_CONSOLIDATION_HIGH = 45.0
LEVEL_TOLERANCE = 0.005
MIN_TOUCHES = 2


def _rsi(snapshots: Mapping[Timeframe, IndicatorSnapshot], timeframe: Timeframe) -> float | None:
    snapshot = snapshots.get(timeframe)
    if snapshot is None:
        return None
    value = snapshot.values.get(RSI_KEY)
    return float(value) if value is not None else None


def htf_rsi_aligned(month_rsi: float, week_rsi: float, side: SignalType) -> bool:
    """Monthly + weekly must agree with the trade direction."""
    if side == SignalType.BUY:
        return month_rsi <= 50.0 and week_rsi <= 50.0
    return month_rsi >= 50.0 and week_rsi >= 50.0


def permission_rsi_side(day_rsi: float) -> SignalType | None:
    """Daily close grants permission: long < 30, short > 70."""
    if RSI_CONSOLIDATION_LOW <= day_rsi <= RSI_CONSOLIDATION_HIGH:
        return None
    if day_rsi < RSI_OVERSOLD:
        return SignalType.BUY
    if day_rsi > RSI_OVERBOUGHT:
        return SignalType.SELL
    return None


def trigger_confirms(side: SignalType, trigger_rsi: float) -> bool:
    """
    4h confirmation after daily permission.
    Same direction, not stuck in 35–45 consolidation.
    """
    if RSI_CONSOLIDATION_LOW <= trigger_rsi <= RSI_CONSOLIDATION_HIGH:
        return False
    if side == SignalType.BUY:
        return trigger_rsi < 50.0
    return trigger_rsi > 50.0


# Back-compat alias used by watchboard / older tests.
def trigger_rsi_side(rsi: float) -> SignalType | None:
    return permission_rsi_side(rsi)


def structure_levels(
    month_candles: Sequence[Candle],
    week_candles: Sequence[Candle],
    *,
    tolerance: float = LEVEL_TOLERANCE,
) -> tuple[list[float], list[float]]:
    """Monthly lines primary; weekly levels included as confirmation structure."""
    supports = multi_touch_supports(
        month_candles, min_touches=MIN_TOUCHES, tolerance=tolerance
    )
    resistances = multi_touch_resistances(
        month_candles, min_touches=MIN_TOUCHES, tolerance=tolerance
    )
    supports.extend(
        multi_touch_supports(week_candles, min_touches=MIN_TOUCHES, tolerance=tolerance)
    )
    resistances.extend(
        multi_touch_resistances(
            week_candles, min_touches=MIN_TOUCHES, tolerance=tolerance
        )
    )
    return supports, resistances


def confirmed_at_htf_structure(
    candle: Candle,
    side: SignalType,
    month_candles: Sequence[Candle],
    week_candles: Sequence[Candle],
    *,
    tolerance: float = LEVEL_TOLERANCE,
) -> tuple[bool, float | None, str]:
    """
    Double/triple wick bottoms (support) → pump / long.
    Double/triple wick tops (resistance) → dump / short.
    """
    if len(month_candles) < 2:
        return False, None, "insufficient monthly candles for wick lines"

    supports, resistances = structure_levels(
        month_candles, week_candles, tolerance=tolerance
    )
    kind, level = nearest_structure_level(
        candle.close,
        supports,
        resistances,
        tolerance=tolerance,
    )

    if kind is None or level is None:
        kind, level = nearest_structure_level(
            candle.low if side == SignalType.BUY else candle.high,
            supports,
            resistances,
            tolerance=tolerance,
        )

    if kind is None or level is None:
        return False, None, "no double/triple HTF wick structure nearby"

    if side == SignalType.BUY:
        touched = (
            kind == "support"
            and (
                abs(candle.low - level) / level <= tolerance
                or candle.low <= level
                or abs(candle.close - level) / level <= tolerance
            )
        )
        if touched:
            return True, level, f"double/triple support at {level:.4f} (pump setup)"
        return False, None, "not at HTF support for long"

    touched = (
        kind == "resistance"
        and (
            abs(candle.high - level) / level <= tolerance
            or candle.high >= level
            or abs(candle.close - level) / level <= tolerance
        )
    )
    if touched:
        return True, level, f"double/triple resistance at {level:.4f} (dump setup)"
    return False, None, "not at HTF resistance for short"


def evaluate_signal(
    symbol: CryptoPair,
    snapshots: Mapping[Timeframe, IndicatorSnapshot],
    trigger_candles: Sequence[Candle],
    month_candles: Sequence[Candle],
    week_candles: Sequence[Candle],
    *,
    permission_timeframe: Timeframe = PERMISSION_TIMEFRAME,
    trigger_timeframe: Timeframe = DEFAULT_TRIGGER_TIMEFRAME,
    tolerance: float = LEVEL_TOLERANCE,
) -> Signal | None:
    """
    1d = permission (RSI extreme), 4h = trigger (confirm + structure touch).
    Monthly/weekly = HTF bias + wick S/R.
    """
    if not trigger_candles:
        return None

    month_rsi = _rsi(snapshots, Timeframe.MONTH_1)
    week_rsi = _rsi(snapshots, Timeframe.WEEK_1)
    day_rsi = _rsi(snapshots, permission_timeframe)
    trigger_rsi = _rsi(snapshots, trigger_timeframe)
    if None in (month_rsi, week_rsi, day_rsi, trigger_rsi):
        return None

    side = permission_rsi_side(day_rsi)
    if side is None:
        return None
    if not htf_rsi_aligned(month_rsi, week_rsi, side):
        return None
    if not trigger_confirms(side, trigger_rsi):
        return None

    candle = trigger_candles[-1]
    confirmed, structure_level, structure_reason = confirmed_at_htf_structure(
        candle,
        side,
        month_candles,
        week_candles,
        tolerance=tolerance,
    )
    if not confirmed or structure_level is None:
        return None

    rsi_parts = (
        f"1M RSI={month_rsi:.1f}",
        f"1w RSI={week_rsi:.1f}",
        f"{permission_timeframe.value} RSI={day_rsi:.1f} (permission)",
        f"{trigger_timeframe.value} RSI={trigger_rsi:.1f} (trigger)",
    )
    return Signal(
        symbol=symbol,
        timeframe=trigger_timeframe,
        signal=side,
        timestamp=candle.close_time,
        reason=(
            f"{structure_reason}; HTF RSI aligned ({', '.join(rsi_parts)}); "
            f"structure_level={structure_level:.4f}"
        ),
        structure_level=structure_level,
    )


class SupportResistanceRSIStrategy:
    """
    HTF wick S/R + dual-TF timing.

    - Monthly/weekly wick double-triple → structure
    - Daily RSI extreme → permission
    - 4h close confirms direction at structure → entry
    """

    def __init__(
        self,
        event_bus: EventBus,
        indicator_engine: IndicatorEngine,
        *,
        permission_timeframe: Timeframe = PERMISSION_TIMEFRAME,
        trigger_timeframe: Timeframe = DEFAULT_TRIGGER_TIMEFRAME,
        zone_tolerance: float = LEVEL_TOLERANCE,
    ):
        self._event_bus = event_bus
        self._engine = indicator_engine
        self._permission_timeframe = permission_timeframe
        self._trigger_timeframe = trigger_timeframe
        self._zone_tolerance = zone_tolerance
        self._event_bus.subscribe(IndicatorUpdatedEvent, self.on_indicator_updated)

    async def on_indicator_updated(self, event: IndicatorUpdatedEvent) -> None:
        if event.snapshot.timeframe != self._trigger_timeframe:
            return

        signal = self.evaluate(event.snapshot.symbol)
        if signal is None:
            return

        await self._event_bus.publish(SignalGeneratedEvent(signal=signal))

    def evaluate(self, symbol: CryptoPair) -> Signal | None:
        needed = (
            *STRUCTURE_TIMEFRAMES,
            self._permission_timeframe,
            self._trigger_timeframe,
        )
        snapshots = {
            timeframe: snapshot
            for timeframe in needed
            if (snapshot := self._engine.get_snapshot(symbol, timeframe)) is not None
        }
        return evaluate_signal(
            symbol,
            snapshots,
            self._engine.get_candles(symbol, self._trigger_timeframe),
            self._engine.get_candles(symbol, Timeframe.MONTH_1),
            self._engine.get_candles(symbol, Timeframe.WEEK_1),
            permission_timeframe=self._permission_timeframe,
            trigger_timeframe=self._trigger_timeframe,
            tolerance=self._zone_tolerance,
        )

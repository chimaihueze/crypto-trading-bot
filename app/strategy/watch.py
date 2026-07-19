"""Live watchboard metrics while waiting for the next trigger close."""

from dataclasses import dataclass

from app.indicators.engine import IndicatorEngine
from app.models.enums import CryptoPair, SignalType
from app.models.timestamp import Timeframe
from app.strategy.sr_rsi import (
    LEVEL_TOLERANCE,
    PERMISSION_TIMEFRAME,
    RSI_CONSOLIDATION_HIGH,
    RSI_CONSOLIDATION_LOW,
    RSI_KEY,
    RSI_OVERBOUGHT,
    RSI_OVERSOLD,
    htf_rsi_aligned,
    permission_rsi_side,
    trigger_confirms,
)
from app.strategy.wick_levels import multi_touch_resistances, multi_touch_supports


@dataclass(frozen=True)
class TaggedLevel:
    price: float
    timeframe: Timeframe


@dataclass(frozen=True)
class SymbolWatch:
    symbol: CryptoPair
    mark: float | None
    month_rsi: float | None
    week_rsi: float | None
    day_rsi: float | None
    trigger_rsi: float | None
    support: TaggedLevel | None
    resistance: TaggedLevel | None
    support_dist_pct: float | None
    resistance_dist_pct: float | None
    state: str

    def format_line(self) -> str:
        mark = f"{self.mark:.2f}" if self.mark is not None else "?"
        rsi = (
            f"RSI 1M={_fmt(self.month_rsi)} 1w={_fmt(self.week_rsi)} "
            f"1d={_fmt(self.day_rsi)} 4h={_fmt(self.trigger_rsi)}"
        )
        levels = (
            f"sup={_format_tagged(self.support, self.support_dist_pct)} "
            f"res={_format_tagged(self.resistance, self.resistance_dist_pct)}"
        )
        return f"{self.symbol.value} mark={mark} | {rsi} | {levels} | {self.state}"


def _fmt(value: float | None) -> str:
    return f"{value:.1f}" if value is not None else "?"


def _format_tagged(level: TaggedLevel | None, dist_pct: float | None) -> str:
    if level is None:
        return "n/a"
    dist = f",{dist_pct:+.2f}%" if dist_pct is not None else ""
    return f"{level.price:.2f}({level.timeframe.value}{dist})"


def _snapshot_rsi(engine: IndicatorEngine, symbol: CryptoPair, timeframe: Timeframe) -> float | None:
    snapshot = engine.get_snapshot(symbol, timeframe)
    if snapshot is None:
        return None
    value = snapshot.values.get(RSI_KEY)
    return float(value) if value is not None else None


def _dist_pct(mark: float, level: float) -> float:
    return ((mark - level) / level) * 100.0


def _tagged_levels(
    engine: IndicatorEngine,
    symbol: CryptoPair,
    *,
    tolerance: float,
) -> tuple[list[TaggedLevel], list[TaggedLevel]]:
    supports: list[TaggedLevel] = []
    resistances: list[TaggedLevel] = []
    for timeframe in (Timeframe.MONTH_1, Timeframe.WEEK_1):
        candles = engine.get_candles(symbol, timeframe)
        for price in multi_touch_supports(candles, tolerance=tolerance):
            supports.append(TaggedLevel(price=price, timeframe=timeframe))
        for price in multi_touch_resistances(candles, tolerance=tolerance):
            resistances.append(TaggedLevel(price=price, timeframe=timeframe))
    return supports, resistances


def _nearest_support(mark: float, levels: list[TaggedLevel]) -> TaggedLevel | None:
    below = [level for level in levels if level.price <= mark]
    if not below:
        return None
    return min(
        below,
        key=lambda level: (
            mark - level.price,
            0 if level.timeframe == Timeframe.MONTH_1 else 1,
        ),
    )


def _nearest_resistance(mark: float, levels: list[TaggedLevel]) -> TaggedLevel | None:
    above = [level for level in levels if level.price >= mark]
    if not above:
        return None
    return min(
        above,
        key=lambda level: (
            level.price - mark,
            0 if level.timeframe == Timeframe.MONTH_1 else 1,
        ),
    )


def describe_symbol_watch(
    engine: IndicatorEngine,
    symbol: CryptoPair,
    *,
    trigger_timeframe: Timeframe,
    permission_timeframe: Timeframe = PERMISSION_TIMEFRAME,
    mark: float | None = None,
    tolerance: float = LEVEL_TOLERANCE,
) -> SymbolWatch:
    month_rsi = _snapshot_rsi(engine, symbol, Timeframe.MONTH_1)
    week_rsi = _snapshot_rsi(engine, symbol, Timeframe.WEEK_1)
    day_rsi = _snapshot_rsi(engine, symbol, permission_timeframe)
    trigger_rsi = _snapshot_rsi(engine, symbol, trigger_timeframe)

    if mark is None:
        candles = engine.get_candles(symbol, trigger_timeframe)
        mark = candles[-1].close if candles else None

    supports, resistances = _tagged_levels(engine, symbol, tolerance=tolerance)
    support = _nearest_support(mark, supports) if mark is not None else None
    resistance = _nearest_resistance(mark, resistances) if mark is not None else None
    support_dist = (
        _dist_pct(mark, support.price) if mark is not None and support is not None else None
    )
    resistance_dist = (
        _dist_pct(mark, resistance.price)
        if mark is not None and resistance is not None
        else None
    )

    state = _setup_state(
        mark=mark,
        month_rsi=month_rsi,
        week_rsi=week_rsi,
        day_rsi=day_rsi,
        trigger_rsi=trigger_rsi,
        support=support.price if support else None,
        resistance=resistance.price if resistance else None,
        tolerance=tolerance,
    )
    return SymbolWatch(
        symbol=symbol,
        mark=mark,
        month_rsi=month_rsi,
        week_rsi=week_rsi,
        day_rsi=day_rsi,
        trigger_rsi=trigger_rsi,
        support=support,
        resistance=resistance,
        support_dist_pct=support_dist,
        resistance_dist_pct=resistance_dist,
        state=state,
    )


def _setup_state(
    *,
    mark: float | None,
    month_rsi: float | None,
    week_rsi: float | None,
    day_rsi: float | None,
    trigger_rsi: float | None,
    support: float | None,
    resistance: float | None,
    tolerance: float,
) -> str:
    if None in (mark, month_rsi, week_rsi, day_rsi, trigger_rsi):
        return "warming_up"

    if RSI_CONSOLIDATION_LOW <= day_rsi <= RSI_CONSOLIDATION_HIGH:
        return "1d consolidating (35-45) — no permission"

    side = permission_rsi_side(day_rsi)
    near_support = (
        support is not None and abs(mark - support) / support <= tolerance * 4
    )
    near_resistance = (
        resistance is not None and abs(mark - resistance) / resistance <= tolerance * 4
    )

    if side is None:
        if day_rsi < 50:
            return f"need 1d RSI<{RSI_OVERSOLD:.0f} for long permission"
        return f"need 1d RSI>{RSI_OVERBOUGHT:.0f} for short permission"

    if not htf_rsi_aligned(month_rsi, week_rsi, side):
        return f"1d permission {side.value} but HTF RSI not aligned"

    if not trigger_confirms(side, trigger_rsi):
        if side == SignalType.BUY:
            return "1d long permission | waiting 4h confirm (RSI<50, not 35-45)"
        return "1d short permission | waiting 4h confirm (RSI>50, not 35-45)"

    if side == SignalType.BUY:
        if near_support:
            return "READY long — waiting next 4h close at support"
        return "1d+4h long ok | need price at HTF support"
    if near_resistance:
        return "READY short — waiting next 4h close at resistance"
    return "1d+4h short ok | need price at HTF resistance"

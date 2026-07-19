from collections.abc import Sequence

from app.models.candle import Candle


def swing_lows(candles: Sequence[Candle], pivot: int = 2) -> list[float]:
    levels: list[float] = []
    for index in range(pivot, len(candles) - pivot):
        low = candles[index].low
        window = candles[index - pivot : index + pivot + 1]
        if low == min(candle.low for candle in window):
            levels.append(low)
    return levels


def swing_highs(candles: Sequence[Candle], pivot: int = 2) -> list[float]:
    levels: list[float] = []
    for index in range(pivot, len(candles) - pivot):
        high = candles[index].high
        window = candles[index - pivot : index + pivot + 1]
        if high == max(candle.high for candle in window):
            levels.append(high)
    return levels


def nearest_level_at_or_below(price: float, levels: Sequence[float]) -> float | None:
    below = [level for level in levels if level <= price]
    return max(below) if below else None


def nearest_level_at_or_above(price: float, levels: Sequence[float]) -> float | None:
    above = [level for level in levels if level >= price]
    return min(above) if above else None


def near_level(price: float, level: float, tolerance: float = 0.005) -> bool:
    if level <= 0:
        return False
    return abs(price - level) / level <= tolerance

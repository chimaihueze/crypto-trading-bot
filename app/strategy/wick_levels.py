from collections.abc import Sequence

from app.models.candle import Candle
from app.strategy.swings import near_level, nearest_level_at_or_above, nearest_level_at_or_below


def wick_highs(candles: Sequence[Candle]) -> list[float]:
    """Prior candle wick highs (monthly/weekly structure lines)."""
    return [candle.high for candle in candles]


def wick_lows(candles: Sequence[Candle]) -> list[float]:
    """Prior candle wick lows (monthly/weekly structure lines)."""
    return [candle.low for candle in candles]


def cluster_levels(
    levels: Sequence[float],
    *,
    tolerance: float = 0.005,
) -> list[tuple[float, int]]:
    """Group nearby wick prices; return (cluster mid, touch count)."""
    if not levels:
        return []

    ordered = sorted(level for level in levels if level > 0)
    clusters: list[list[float]] = [[ordered[0]]]
    for level in ordered[1:]:
        anchor = sum(clusters[-1]) / len(clusters[-1])
        if abs(level - anchor) / anchor <= tolerance:
            clusters[-1].append(level)
        else:
            clusters.append([level])

    return [(sum(cluster) / len(cluster), len(cluster)) for cluster in clusters]


def multi_touch_levels(
    levels: Sequence[float],
    *,
    min_touches: int = 2,
    tolerance: float = 0.005,
) -> list[float]:
    return [
        price
        for price, touches in cluster_levels(levels, tolerance=tolerance)
        if touches >= min_touches
    ]


def multi_touch_supports(
    candles: Sequence[Candle],
    *,
    min_touches: int = 2,
    tolerance: float = 0.005,
) -> list[float]:
    return multi_touch_levels(
        wick_lows(candles),
        min_touches=min_touches,
        tolerance=tolerance,
    )


def multi_touch_resistances(
    candles: Sequence[Candle],
    *,
    min_touches: int = 2,
    tolerance: float = 0.005,
) -> list[float]:
    return multi_touch_levels(
        wick_highs(candles),
        min_touches=min_touches,
        tolerance=tolerance,
    )


def _nearest_within_tolerance(
    price: float,
    levels: Sequence[float],
    *,
    tolerance: float,
) -> float | None:
    nearby = [level for level in levels if near_level(price, level, tolerance)]
    if not nearby:
        return None
    return min(nearby, key=lambda level: abs(price - level))


def nearest_structure_level(
    price: float,
    supports: Sequence[float],
    resistances: Sequence[float],
    *,
    tolerance: float = 0.005,
) -> tuple[str | None, float | None]:
    """Return ('support'|'resistance', level) if price is near a multi-touch line."""
    support = _nearest_within_tolerance(price, supports, tolerance=tolerance)
    if support is None:
        # Allow a slight wick pierce below the cluster mid.
        support = nearest_level_at_or_below(price * (1.0 + tolerance), supports)
        if support is not None and not near_level(price, support, tolerance * 2):
            support = None

    resistance = _nearest_within_tolerance(price, resistances, tolerance=tolerance)
    if resistance is None:
        resistance = nearest_level_at_or_above(price * (1.0 - tolerance), resistances)
        if resistance is not None and not near_level(price, resistance, tolerance * 2):
            resistance = None

    if support is not None and resistance is not None:
        if abs(price - support) <= abs(price - resistance):
            return "support", support
        return "resistance", resistance
    if support is not None:
        return "support", support
    if resistance is not None:
        return "resistance", resistance
    return None, None

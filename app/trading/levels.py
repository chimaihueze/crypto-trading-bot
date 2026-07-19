from collections.abc import Sequence

from app.models.candle import Candle
from app.models.enums import SignalType
from app.strategy.swings import (
    nearest_level_at_or_above,
    nearest_level_at_or_below,
    swing_highs,
    swing_lows,
)
from app.trading.plan import TradePlan, quantity_for_risk, sides_for_signal

# Beyond HTF wick line (accepted: ~0.1–0.25%).
SWEEP_BUFFER = 0.002


def build_trade_plan(
    signal_type: SignalType,
    candles: Sequence[Candle],
    risk_amount: float,
    *,
    structure_level: float | None = None,
    reward_ratio: float = 2.0,
    sweep_buffer: float = SWEEP_BUFFER,
) -> TradePlan | None:
    if len(candles) < 1:
        return None

    sides = sides_for_signal(signal_type)
    if sides is None:
        return None

    order_side, position_side = sides
    entry = candles[-1].close
    supports = swing_lows(candles) if len(candles) >= 5 else []
    resistances = swing_highs(candles) if len(candles) >= 5 else []

    if signal_type == SignalType.BUY:
        support = structure_level
        if support is None:
            support = nearest_level_at_or_below(entry, supports)
        if support is None:
            return None
        stop_loss = support * (1.0 - sweep_buffer)
        if stop_loss >= entry:
            return None
        min_target = entry + reward_ratio * (entry - stop_loss)
        resistance = nearest_level_at_or_above(entry, resistances)
        take_profit = (
            resistance
            if resistance is not None and resistance >= min_target
            else min_target
        )
    else:
        resistance = structure_level
        if resistance is None:
            resistance = nearest_level_at_or_above(entry, resistances)
        if resistance is None:
            return None
        stop_loss = resistance * (1.0 + sweep_buffer)
        if stop_loss <= entry:
            return None
        min_target = entry - reward_ratio * (stop_loss - entry)
        support = nearest_level_at_or_below(entry, supports)
        take_profit = (
            support
            if support is not None and support <= min_target
            else min_target
        )

    quantity = quantity_for_risk(risk_amount, entry, stop_loss)
    if quantity is None:
        return None

    return TradePlan(
        side=order_side,
        position_side=position_side,
        entry_price=entry,
        stop_loss=stop_loss,
        take_profit=take_profit,
        quantity=quantity,
        risk_amount=risk_amount,
        reward_ratio=reward_ratio,
    )

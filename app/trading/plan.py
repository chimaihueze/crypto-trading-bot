from dataclasses import dataclass

from app.models.enums import OrderSide, PositionSide, SignalType


@dataclass(frozen=True)
class TradePlan:
    side: OrderSide
    position_side: PositionSide
    entry_price: float
    stop_loss: float
    take_profit: float
    quantity: float
    risk_amount: float
    reward_ratio: float


def quantity_for_risk(
    risk_amount: float,
    entry_price: float,
    stop_loss: float,
) -> float | None:
    stop_distance = abs(entry_price - stop_loss)
    if stop_distance <= 0 or risk_amount <= 0:
        return None
    return risk_amount / stop_distance


def sides_for_signal(signal_type: SignalType) -> tuple[OrderSide, PositionSide] | None:
    if signal_type == SignalType.BUY:
        return OrderSide.BUY, PositionSide.LONG
    if signal_type == SignalType.SELL:
        return OrderSide.SELL, PositionSide.SHORT
    return None

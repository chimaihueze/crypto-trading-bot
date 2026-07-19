from app.events.base import Event
from app.models.signal import Signal


class SignalApprovedEvent(Event):
    signal: Signal
    risk_amount: float
    leverage: int
    reason: str

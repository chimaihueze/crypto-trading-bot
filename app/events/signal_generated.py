from app.events.base import Event
from app.models.signal import Signal


class SignalGeneratedEvent(Event):
    signal: Signal

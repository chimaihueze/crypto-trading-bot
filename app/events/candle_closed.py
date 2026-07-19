from app.events.base import Event
from app.models.candle import Candle


class CandleClosedEvent(Event):
    candle: Candle
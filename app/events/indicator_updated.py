from app.events.base import Event
from app.models.indicator_snapshot import IndicatorSnapshot


class IndicatorUpdatedEvent(Event):
    snapshot: IndicatorSnapshot
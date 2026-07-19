from app.events.base import Event
from app.models.position import Position


class TradeOpenedEvent(Event):
    position: Position
    order_id: str | None = None

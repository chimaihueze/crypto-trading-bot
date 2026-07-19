from app.events.base import Event
from app.models.enums import CryptoPair
from app.models.position import Position


class TradeClosedEvent(Event):
    position: Position
    exit_price: float
    pnl: float
    reason: str
    symbol: CryptoPair

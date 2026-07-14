
from pydantic import BaseModel


class Portfolio(BaseModel):
    balance: float
    equity: float
    used_margin: float
    available_margin: float
    daily_pnl: float
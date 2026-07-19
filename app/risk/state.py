from dataclasses import dataclass, field
from datetime import date, datetime

from app.models.enums import CryptoPair


@dataclass
class RiskState:
    capital: float
    equity: float
    peak_equity: float
    daily_pnl: float = 0.0
    weekly_pnl: float = 0.0
    consecutive_losses: int = 0
    open_symbols: set[CryptoPair] = field(default_factory=set)
    current_day: date | None = None
    current_week: tuple[int, int] | None = None

    @classmethod
    def from_capital(cls, capital: float) -> "RiskState":
        return cls(capital=capital, equity=capital, peak_equity=capital)

    @property
    def open_positions(self) -> int:
        return len(self.open_symbols)

    def roll_periods(self, moment: datetime) -> None:
        day = moment.date()
        week = day.isocalendar()[:2]

        if self.current_day != day:
            self.daily_pnl = 0.0
            self.current_day = day

        if self.current_week != week:
            self.weekly_pnl = 0.0
            self.current_week = week

    def register_open(self, symbol: CryptoPair) -> None:
        self.open_symbols.add(symbol)

    def register_close(self, symbol: CryptoPair, pnl: float) -> None:
        self.open_symbols.discard(symbol)
        self.equity += pnl
        self.daily_pnl += pnl
        self.weekly_pnl += pnl
        self.peak_equity = max(self.peak_equity, self.equity)

        if pnl < 0:
            self.consecutive_losses += 1
        else:
            self.consecutive_losses = 0

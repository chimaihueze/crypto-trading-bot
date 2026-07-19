from dataclasses import dataclass


@dataclass(frozen=True)
class RiskLimits:
    max_open_positions: int = 3
    risk_per_trade: float = 5.0
    min_risk_per_trade: float = 3.0
    max_risk_per_trade: float = 5.0
    max_daily_loss_pct: float = 0.008
    max_weekly_loss_pct: float = 0.008
    max_drawdown_pct: float = 0.005
    max_consecutive_losses: int = 2
    default_leverage: int = 3
    max_leverage: int = 5

    def __post_init__(self) -> None:
        if not (
            self.min_risk_per_trade
            <= self.risk_per_trade
            <= self.max_risk_per_trade
        ):
            raise ValueError(
                "risk_per_trade must be between "
                f"{self.min_risk_per_trade} and {self.max_risk_per_trade}"
            )

from dataclasses import dataclass
from datetime import datetime

from loguru import logger

from app.events.event_bus import EventBus
from app.events.signal_approved import SignalApprovedEvent
from app.events.signal_generated import SignalGeneratedEvent
from app.models.enums import SignalType
from app.models.signal import Signal
from app.risk.limits import RiskLimits
from app.risk.sessions import in_trading_session
from app.risk.state import RiskState


@dataclass(frozen=True)
class RiskDecision:
    approved: bool
    reason: str
    risk_amount: float = 0.0
    leverage: int = 0


class RiskGate:
    def __init__(
        self,
        event_bus: EventBus,
        state: RiskState,
        limits: RiskLimits | None = None,
    ):
        self._event_bus = event_bus
        self._state = state
        self._limits = limits or RiskLimits()
        self._halt_announced = False
        self._event_bus.subscribe(SignalGeneratedEvent, self.on_signal_generated)

    @property
    def state(self) -> RiskState:
        return self._state

    async def on_signal_generated(self, event: SignalGeneratedEvent) -> None:
        decision = self.evaluate(event.signal)
        if not decision.approved:
            self._log_rejection(event.signal, decision.reason)
            return

        self._halt_announced = False
        await self._event_bus.publish(
            SignalApprovedEvent(
                signal=event.signal,
                risk_amount=decision.risk_amount,
                leverage=decision.leverage,
                reason=decision.reason,
            )
        )

    def _log_rejection(self, signal: Signal, reason: str) -> None:
        is_halt = reason.startswith("halted")
        if is_halt:
            if self._halt_announced:
                return
            self._halt_announced = True
            logger.warning(
                "risk halt | {} — further signals suppressed until reset",
                reason,
            )
            return

        logger.info(
            "risk rejected | {} {} | {}",
            signal.symbol.value,
            signal.signal.value,
            reason,
        )

    def evaluate(self, signal: Signal, *, now: datetime | None = None) -> RiskDecision:
        moment = now or signal.timestamp
        self._state.roll_periods(moment)

        if signal.signal == SignalType.HOLD:
            return RiskDecision(False, "hold signals are not tradeable")

        if not in_trading_session(moment):
            return RiskDecision(False, "outside Asia/London/New York sessions")

        if self._state.consecutive_losses >= self._limits.max_consecutive_losses:
            return RiskDecision(
                False,
                f"halted after {self._limits.max_consecutive_losses} consecutive losses",
            )

        drawdown = self._drawdown_pct()
        if drawdown >= self._limits.max_drawdown_pct:
            return RiskDecision(
                False,
                f"max drawdown reached ({drawdown:.2%} >= {self._limits.max_drawdown_pct:.2%})",
            )

        daily_limit = self._state.capital * self._limits.max_daily_loss_pct
        if self._state.daily_pnl <= -daily_limit:
            return RiskDecision(False, "daily loss limit reached")

        weekly_limit = self._state.capital * self._limits.max_weekly_loss_pct
        if self._state.weekly_pnl <= -weekly_limit:
            return RiskDecision(False, "weekly loss limit reached")

        if self._state.open_positions >= self._limits.max_open_positions:
            return RiskDecision(
                False,
                f"max open positions reached ({self._limits.max_open_positions})",
            )

        if signal.symbol in self._state.open_symbols:
            return RiskDecision(False, f"already in position for {signal.symbol.value}")

        return RiskDecision(
            approved=True,
            reason="risk checks passed",
            risk_amount=self._limits.risk_per_trade,
            leverage=self._limits.default_leverage,
        )

    def _drawdown_pct(self) -> float:
        if self._state.peak_equity <= 0:
            return 0.0
        return (self._state.peak_equity - self._state.equity) / self._state.peak_equity

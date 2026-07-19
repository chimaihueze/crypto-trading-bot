from datetime import datetime, timezone

import pytest

from app.events.event_bus import EventBus
from app.events.signal_approved import SignalApprovedEvent
from app.events.signal_generated import SignalGeneratedEvent
from app.models.enums import CryptoPair, SignalType
from app.models.signal import Signal
from app.models.timestamp import Timeframe
from app.risk.gate import RiskGate
from app.risk.limits import RiskLimits
from app.risk.sessions import in_trading_session
from app.risk.state import RiskState


def make_signal(
    *,
    symbol: CryptoPair = CryptoPair.BTCUSDT,
    signal: SignalType = SignalType.BUY,
    hour: int = 14,
) -> Signal:
    return Signal(
        symbol=symbol,
        timeframe=Timeframe.HOUR_4,
        signal=signal,
        timestamp=datetime(2026, 1, 5, hour, 0, tzinfo=timezone.utc),
        reason="test",
    )


def test_session_windows():
    assert in_trading_session(datetime(2026, 1, 5, 8, 0, tzinfo=timezone.utc))
    assert in_trading_session(datetime(2026, 1, 5, 14, 0, tzinfo=timezone.utc))
    assert not in_trading_session(datetime(2026, 1, 5, 23, 0, tzinfo=timezone.utc))


def test_approves_signal_inside_session():
    gate = RiskGate(EventBus(), RiskState.from_capital(10_000))
    decision = gate.evaluate(make_signal(hour=14))

    assert decision.approved is True
    assert decision.risk_amount == 5.0
    assert decision.leverage == 3


def test_rejects_outside_session():
    gate = RiskGate(EventBus(), RiskState.from_capital(10_000))
    decision = gate.evaluate(make_signal(hour=23))

    assert decision.approved is False
    assert "session" in decision.reason


def test_rejects_when_max_positions_reached():
    state = RiskState.from_capital(10_000)
    state.register_open(CryptoPair.ETHUSDT)
    state.register_open(CryptoPair.BNBUSDT)
    state.register_open(CryptoPair.TAOUSDT)
    gate = RiskGate(EventBus(), state)

    decision = gate.evaluate(make_signal())
    assert decision.approved is False
    assert "max open positions" in decision.reason


def test_rejects_duplicate_symbol():
    state = RiskState.from_capital(10_000)
    state.register_open(CryptoPair.BTCUSDT)
    gate = RiskGate(EventBus(), state)

    decision = gate.evaluate(make_signal(symbol=CryptoPair.BTCUSDT))
    assert decision.approved is False
    assert "already in position" in decision.reason


def test_rejects_after_consecutive_losses():
    state = RiskState.from_capital(10_000)
    state.consecutive_losses = 2
    gate = RiskGate(EventBus(), state)

    decision = gate.evaluate(make_signal())
    assert decision.approved is False
    assert "consecutive losses" in decision.reason


def test_rejects_daily_loss_limit():
    state = RiskState.from_capital(10_000)
    state.daily_pnl = -80.0  # 0.8% of 10k
    state.current_day = make_signal().timestamp.date()
    gate = RiskGate(EventBus(), state)

    decision = gate.evaluate(make_signal())
    assert decision.approved is False
    assert "daily loss" in decision.reason


def test_rejects_max_drawdown():
    state = RiskState.from_capital(10_000)
    state.equity = 9_940  # 0.6% drawdown > 0.5%
    state.peak_equity = 10_000
    gate = RiskGate(EventBus(), state)

    decision = gate.evaluate(make_signal())
    assert decision.approved is False
    assert "drawdown" in decision.reason


def test_register_close_resets_consecutive_losses_on_win():
    state = RiskState.from_capital(10_000)
    state.register_open(CryptoPair.BTCUSDT)
    state.consecutive_losses = 1
    state.register_close(CryptoPair.BTCUSDT, pnl=10.0)

    assert state.consecutive_losses == 0
    assert state.open_positions == 0
    assert state.equity == 10_010


@pytest.mark.asyncio
async def test_gate_publishes_approved_event():
    event_bus = EventBus()
    gate = RiskGate(event_bus, RiskState.from_capital(10_000))
    received: list[SignalApprovedEvent] = []

    async def capture(event: SignalApprovedEvent) -> None:
        received.append(event)

    event_bus.subscribe(SignalApprovedEvent, capture)
    await event_bus.publish(SignalGeneratedEvent(signal=make_signal(hour=14)))

    assert len(received) == 1
    assert received[0].risk_amount == 5.0
    assert received[0].leverage == 3
    assert gate.state.open_positions == 0  # approval does not open a position


@pytest.mark.asyncio
async def test_gate_does_not_publish_when_rejected():
    event_bus = EventBus()
    RiskGate(event_bus, RiskState.from_capital(10_000), RiskLimits())
    received: list[SignalApprovedEvent] = []

    async def capture(event: SignalApprovedEvent) -> None:
        received.append(event)

    event_bus.subscribe(SignalApprovedEvent, capture)
    await event_bus.publish(SignalGeneratedEvent(signal=make_signal(hour=23)))

    assert received == []


@pytest.mark.asyncio
async def test_halt_is_logged_once():
    event_bus = EventBus()
    state = RiskState.from_capital(10_000)
    state.consecutive_losses = 2
    gate = RiskGate(event_bus, state)

    first = gate.evaluate(make_signal())
    second = gate.evaluate(make_signal(symbol=CryptoPair.ETHUSDT))

    assert first.approved is False
    assert second.approved is False
    assert first.reason.startswith("halted")

    gate._log_rejection(make_signal(), first.reason)
    gate._log_rejection(make_signal(symbol=CryptoPair.ETHUSDT), second.reason)
    assert gate._halt_announced is True

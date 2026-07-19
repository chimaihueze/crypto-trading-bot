from datetime import datetime, timedelta, timezone

import pytest

from app.events.event_bus import EventBus
from app.events.indicator_updated import IndicatorUpdatedEvent
from app.events.signal_generated import SignalGeneratedEvent
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.models.candle import Candle
from app.models.enums import CryptoPair, SignalType
from app.models.indicator_snapshot import IndicatorSnapshot
from app.models.timestamp import Timeframe
from app.strategy.sr_rsi import (
    SupportResistanceRSIStrategy,
    evaluate_signal,
    mtf_rsi_bias,
)
from app.strategy.swings import swing_highs, swing_lows


def make_candle(
    *,
    index: int,
    open_: float,
    high: float,
    low: float,
    close: float,
    symbol: CryptoPair = CryptoPair.BTCUSDT,
    timeframe: Timeframe = Timeframe.HOUR_4,
) -> Candle:
    open_time = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=4 * index)
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=1_000,
        open_time=open_time,
        close_time=open_time + timedelta(hours=4),
    )


def make_snapshot(
    timeframe: Timeframe,
    rsi: float,
    *,
    symbol: CryptoPair = CryptoPair.BTCUSDT,
) -> IndicatorSnapshot:
    return IndicatorSnapshot(
        symbol=symbol,
        timeframe=timeframe,
        timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
        values={"rsi_14": rsi},
    )


def test_swing_lows_and_highs_detect_pivots():
    candles = [
        make_candle(index=0, open_=110, high=112, low=109, close=111),
        make_candle(index=1, open_=111, high=113, low=110, close=112),
        make_candle(index=2, open_=112, high=112, low=100, close=101),  # swing low
        make_candle(index=3, open_=101, high=108, low=101, close=107),
        make_candle(index=4, open_=107, high=120, low=106, close=118),  # swing high
        make_candle(index=5, open_=118, high=119, low=115, close=116),
        make_candle(index=6, open_=116, high=117, low=114, close=115),
    ]

    assert 100.0 in swing_lows(candles, pivot=2)
    assert 120.0 in swing_highs(candles, pivot=2)


def test_mtf_rsi_bias_requires_higher_timeframe_agreement():
    bullish = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 55),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 58),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 52),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 45),
    }
    assert mtf_rsi_bias(bullish) == SignalType.BUY

    mixed = {
        **bullish,
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 40),
    }
    assert mtf_rsi_bias(mixed) is None


def test_evaluate_signal_emits_buy_on_support_confirmation():
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 60),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 58),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 55),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 48),
    }
    candles = [
        make_candle(index=0, open_=110, high=112, low=109, close=111),
        make_candle(index=1, open_=111, high=113, low=110, close=112),
        make_candle(index=2, open_=112, high=112, low=100, close=101),
        make_candle(index=3, open_=101, high=108, low=101, close=107),
        make_candle(index=4, open_=107, high=111, low=106, close=110),
        make_candle(index=5, open_=110, high=111, low=104, close=105),
        # Touches support near 100 and closes bullish.
        make_candle(index=6, open_=100.2, high=103, low=99.8, close=102.5),
    ]

    signal = evaluate_signal(CryptoPair.BTCUSDT, snapshots, candles)

    assert signal is not None
    assert signal.signal == SignalType.BUY
    assert "support" in signal.reason


def test_evaluate_signal_emits_sell_on_resistance_confirmation():
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 40),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 42),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 45),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 55),
    }
    candles = [
        make_candle(index=0, open_=90, high=92, low=89, close=91),
        make_candle(index=1, open_=91, high=93, low=90, close=92),
        make_candle(index=2, open_=92, high=100, low=91, close=99),  # swing high
        make_candle(index=3, open_=99, high=99, low=94, close=95),
        make_candle(index=4, open_=95, high=97, low=93, close=94),
        make_candle(index=5, open_=94, high=96, low=92, close=93),
        # Rejects resistance near 100 and closes bearish.
        make_candle(index=6, open_=99.5, high=100.2, low=97, close=97.5),
    ]

    signal = evaluate_signal(CryptoPair.BTCUSDT, snapshots, candles)

    assert signal is not None
    assert signal.signal == SignalType.SELL
    assert "resistance" in signal.reason


@pytest.mark.asyncio
async def test_strategy_publishes_only_on_execution_timeframe():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.HOUR_4, RSIIndicator(14))
    strategy = SupportResistanceRSIStrategy(event_bus, engine)

    received: list[SignalGeneratedEvent] = []

    async def capture(event: SignalGeneratedEvent) -> None:
        received.append(event)

    event_bus.subscribe(SignalGeneratedEvent, capture)

    # Force a BUY evaluation path via direct evaluate after stubbing engine state.
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 60),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 58),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 55),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 48),
    }
    candles = [
        make_candle(index=0, open_=110, high=112, low=109, close=111),
        make_candle(index=1, open_=111, high=113, low=110, close=112),
        make_candle(index=2, open_=112, high=112, low=100, close=101),
        make_candle(index=3, open_=101, high=108, low=101, close=107),
        make_candle(index=4, open_=107, high=111, low=106, close=110),
        make_candle(index=5, open_=110, high=111, low=104, close=105),
        make_candle(index=6, open_=100.2, high=103, low=99.8, close=102.5),
    ]
    engine._snapshots.update(
        {(CryptoPair.BTCUSDT, timeframe): snapshot for timeframe, snapshot in snapshots.items()}
    )
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.HOUR_4)].extend(candles)

    await strategy.on_indicator_updated(
        IndicatorUpdatedEvent(snapshot=snapshots[Timeframe.DAY_1])
    )
    assert received == []

    await strategy.on_indicator_updated(
        IndicatorUpdatedEvent(snapshot=snapshots[Timeframe.HOUR_4])
    )
    assert len(received) == 1
    assert received[0].signal.signal == SignalType.BUY

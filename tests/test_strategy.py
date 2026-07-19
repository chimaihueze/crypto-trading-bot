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
    htf_rsi_aligned,
    permission_rsi_side,
    trigger_confirms,
)
from app.strategy.swings import swing_highs, swing_lows
from app.strategy.wick_levels import multi_touch_resistances, multi_touch_supports


def make_candle(
    *,
    index: int,
    open_: float,
    high: float,
    low: float,
    close: float,
    symbol: CryptoPair = CryptoPair.BTCUSDT,
    timeframe: Timeframe = Timeframe.HOUR_4,
    hours: int = 4,
) -> Candle:
    open_time = datetime(2026, 1, 1, tzinfo=timezone.utc) + timedelta(hours=hours * index)
    return Candle(
        symbol=symbol,
        timeframe=timeframe,
        open=open_,
        high=high,
        low=low,
        close=close,
        volume=1_000,
        open_time=open_time,
        close_time=open_time + timedelta(hours=hours),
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


def double_bottom_month_candles() -> list[Candle]:
    return [
        make_candle(
            index=0, open_=110, high=115, low=100, close=112, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=1, open_=112, high=120, low=108, close=118, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=2, open_=118, high=122, low=100.2, close=105, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=3, open_=105, high=110, low=102, close=108, timeframe=Timeframe.MONTH_1, hours=720
        ),
    ]


def double_top_month_candles() -> list[Candle]:
    return [
        make_candle(
            index=0, open_=90, high=100, low=88, close=95, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=1, open_=95, high=97, low=90, close=92, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=2, open_=92, high=100.3, low=91, close=96, timeframe=Timeframe.MONTH_1, hours=720
        ),
        make_candle(
            index=3, open_=96, high=98, low=93, close=94, timeframe=Timeframe.MONTH_1, hours=720
        ),
    ]


def test_swing_lows_and_highs_detect_pivots():
    candles = [
        make_candle(index=0, open_=110, high=112, low=109, close=111),
        make_candle(index=1, open_=111, high=113, low=110, close=112),
        make_candle(index=2, open_=112, high=112, low=100, close=101),
        make_candle(index=3, open_=101, high=108, low=101, close=107),
        make_candle(index=4, open_=107, high=120, low=106, close=118),
        make_candle(index=5, open_=118, high=119, low=115, close=116),
        make_candle(index=6, open_=116, high=117, low=114, close=115),
    ]

    assert 100.0 in swing_lows(candles, pivot=2)
    assert 120.0 in swing_highs(candles, pivot=2)


def test_multi_touch_wick_levels():
    supports = multi_touch_supports(double_bottom_month_candles(), tolerance=0.005)
    assert any(abs(level - 100.0) / 100.0 <= 0.01 for level in supports)

    resistances = multi_touch_resistances(double_top_month_candles(), tolerance=0.005)
    assert any(abs(level - 100.0) / 100.0 <= 0.01 for level in resistances)


def test_permission_and_trigger_rules():
    assert permission_rsi_side(25.0) == SignalType.BUY
    assert permission_rsi_side(75.0) == SignalType.SELL
    assert permission_rsi_side(40.0) is None
    assert trigger_confirms(SignalType.BUY, 28.0)
    assert not trigger_confirms(SignalType.BUY, 40.0)  # consolidation
    assert not trigger_confirms(SignalType.BUY, 55.0)
    assert htf_rsi_aligned(40.0, 45.0, SignalType.BUY)


def test_evaluate_signal_emits_buy_with_daily_permission_and_4h_trigger():
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 40),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 42),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 25),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 28),
    }
    trigger = [
        make_candle(index=0, open_=105, high=106, low=104, close=105),
        make_candle(index=1, open_=100.5, high=103, low=99.8, close=102.0),
    ]
    week = [
        make_candle(
            index=0, open_=110, high=112, low=100.1, close=108, timeframe=Timeframe.WEEK_1, hours=168
        ),
        make_candle(
            index=1, open_=108, high=111, low=101, close=109, timeframe=Timeframe.WEEK_1, hours=168
        ),
    ]

    signal = evaluate_signal(
        CryptoPair.BTCUSDT,
        snapshots,
        trigger,
        double_bottom_month_candles(),
        week,
    )

    assert signal is not None
    assert signal.signal == SignalType.BUY
    assert signal.timeframe == Timeframe.HOUR_4
    assert "permission" in signal.reason


def test_evaluate_signal_emits_sell_with_daily_permission_and_4h_trigger():
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 58),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 62),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 75),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 62),
    }
    trigger = [
        make_candle(index=0, open_=96, high=98, low=95, close=97),
        make_candle(index=1, open_=99.0, high=100.4, low=97.5, close=98.0),
    ]
    week = [
        make_candle(
            index=0, open_=90, high=100.1, low=88, close=95, timeframe=Timeframe.WEEK_1, hours=168
        ),
        make_candle(
            index=1, open_=95, high=99, low=92, close=96, timeframe=Timeframe.WEEK_1, hours=168
        ),
    ]

    signal = evaluate_signal(
        CryptoPair.BTCUSDT,
        snapshots,
        trigger,
        double_top_month_candles(),
        week,
    )

    assert signal is not None
    assert signal.signal == SignalType.SELL


def test_evaluate_signal_skips_without_daily_permission():
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 40),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 42),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 55),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 25),
    }
    trigger = [make_candle(index=0, open_=100.5, high=103, low=99.8, close=102.0)]
    signal = evaluate_signal(
        CryptoPair.BTCUSDT,
        snapshots,
        trigger,
        double_bottom_month_candles(),
        [],
    )
    assert signal is None


def test_evaluate_signal_skips_without_4h_confirm():
    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 40),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 42),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 25),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 60),
    }
    trigger = [
        make_candle(index=0, open_=100.5, high=103, low=99.8, close=102.0),
    ]
    signal = evaluate_signal(
        CryptoPair.BTCUSDT,
        snapshots,
        trigger,
        double_bottom_month_candles(),
        [],
    )
    assert signal is None


@pytest.mark.asyncio
async def test_strategy_publishes_only_on_4h_trigger():
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    engine.register(CryptoPair.BTCUSDT, Timeframe.HOUR_4, RSIIndicator(14))
    strategy = SupportResistanceRSIStrategy(event_bus, engine)

    received: list[SignalGeneratedEvent] = []

    async def capture(event: SignalGeneratedEvent) -> None:
        received.append(event)

    event_bus.subscribe(SignalGeneratedEvent, capture)

    snapshots = {
        Timeframe.MONTH_1: make_snapshot(Timeframe.MONTH_1, 40),
        Timeframe.WEEK_1: make_snapshot(Timeframe.WEEK_1, 42),
        Timeframe.DAY_1: make_snapshot(Timeframe.DAY_1, 25),
        Timeframe.HOUR_4: make_snapshot(Timeframe.HOUR_4, 28),
    }
    trigger = [
        make_candle(index=0, open_=105, high=106, low=104, close=105),
        make_candle(index=1, open_=100.5, high=103, low=99.8, close=102.0),
    ]
    week = [
        make_candle(
            index=0, open_=110, high=112, low=100.1, close=108, timeframe=Timeframe.WEEK_1, hours=168
        ),
        make_candle(
            index=1, open_=108, high=111, low=101, close=109, timeframe=Timeframe.WEEK_1, hours=168
        ),
    ]
    engine._snapshots.update(
        {(CryptoPair.BTCUSDT, timeframe): snapshot for timeframe, snapshot in snapshots.items()}
    )
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.HOUR_4)].extend(trigger)
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.MONTH_1)].extend(double_bottom_month_candles())
    engine._candles[(CryptoPair.BTCUSDT, Timeframe.WEEK_1)].extend(week)

    await strategy.on_indicator_updated(
        IndicatorUpdatedEvent(snapshot=snapshots[Timeframe.DAY_1])
    )
    assert received == []

    await strategy.on_indicator_updated(
        IndicatorUpdatedEvent(snapshot=snapshots[Timeframe.HOUR_4])
    )
    assert len(received) == 1
    assert received[0].signal.signal == SignalType.BUY

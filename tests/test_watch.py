from datetime import datetime, timezone

from app.events.event_bus import EventBus
from app.indicators.engine import IndicatorEngine
from app.models.candle import Candle
from app.models.enums import CryptoPair
from app.models.indicator_snapshot import IndicatorSnapshot
from app.models.timestamp import Timeframe
from app.strategy.watch import describe_symbol_watch


def test_describe_symbol_watch_formats_metrics():
    engine = IndicatorEngine(EventBus())
    symbol = CryptoPair.BTCUSDT
    ts = datetime(2026, 1, 5, tzinfo=timezone.utc)

    for timeframe, rsi in (
        (Timeframe.MONTH_1, 42.0),
        (Timeframe.WEEK_1, 44.0),
        (Timeframe.DAY_1, 40.0),
        (Timeframe.HOUR_4, 48.0),
    ):
        engine._snapshots[(symbol, timeframe)] = IndicatorSnapshot(
            symbol=symbol,
            timeframe=timeframe,
            timestamp=ts,
            values={"rsi_14": rsi},
        )

    engine._candles[(symbol, Timeframe.MONTH_1)].extend(
        [
            Candle(
                symbol=symbol,
                timeframe=Timeframe.MONTH_1,
                open=110,
                high=115,
                low=100,
                close=112,
                volume=1,
                open_time=ts,
                close_time=ts,
            ),
            Candle(
                symbol=symbol,
                timeframe=Timeframe.MONTH_1,
                open=112,
                high=120,
                low=100.2,
                close=105,
                volume=1,
                open_time=ts,
                close_time=ts,
            ),
        ]
    )

    watch = describe_symbol_watch(
        engine,
        symbol,
        trigger_timeframe=Timeframe.HOUR_4,
        mark=102.0,
    )
    line = watch.format_line()
    assert "BTCUSDT" in line
    assert "RSI 1M=42.0" in line
    assert "1d=40.0" in line
    assert "4h=48.0" in line
    assert watch.support is not None
    assert watch.support.timeframe in (Timeframe.MONTH_1, Timeframe.WEEK_1)

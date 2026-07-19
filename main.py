import asyncio
from datetime import datetime, timezone

from loguru import logger

from app.core.config import settings
from app.core.universe import (
    EXECUTION_TIMEFRAME,
    PERMISSION_TIMEFRAME,
    STRATEGY_TIMEFRAMES,
    TRADED_PAIRS,
    TRIGGER_TIMEFRAME,
)
from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.trade_closed import TradeClosedEvent
from app.events.trade_opened import TradeOpenedEvent
from app.indicators.ema import EMAIndicator
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.market_data.constants import TIMEFRAME_DELTAS
from app.market_data.pipeline import publish_closed_candles
from app.models.enums import CryptoPair, PositionSide
from app.risk.gate import RiskGate
from app.risk.limits import RiskLimits
from app.risk.state import RiskState
from app.runtime.bootstrap import build_backends
from app.strategy.sr_rsi import SupportResistanceRSIStrategy
from app.strategy.watch import describe_symbol_watch
from app.trading.manager import TradeManager


def on_trade_opened(event: TradeOpenedEvent) -> None:
    position = event.position
    logger.info(
        "opened | {} {} qty={:.6f} entry={:.4f} sl={:.4f} tp={:.4f} lev={}x",
        position.symbol.value,
        position.side.value,
        position.quantity,
        position.entry_price,
        position.stop_loss,
        position.take_profit,
        position.leverage,
    )


def on_trade_closed(event: TradeClosedEvent) -> None:
    logger.info(
        "closed | {} exit={:.4f} pnl={:.4f} | {}",
        event.symbol.value,
        event.exit_price,
        event.pnl,
        event.reason,
    )


def register_strategy_indicators(engine: IndicatorEngine) -> None:
    for symbol in TRADED_PAIRS:
        for timeframe in STRATEGY_TIMEFRAMES:
            engine.register(symbol, timeframe, RSIIndicator(14))
            if timeframe == EXECUTION_TIMEFRAME:
                engine.register(symbol, timeframe, EMAIndicator(20))
                engine.register(symbol, timeframe, EMAIndicator(50))


def _next_close_eta(now: datetime) -> str:
    delta = TIMEFRAME_DELTAS[TRIGGER_TIMEFRAME]
    seconds = int(delta.total_seconds())
    epoch = int(now.timestamp())
    next_close = ((epoch // seconds) + 1) * seconds
    remaining = max(next_close - epoch, 0)
    hours, rem = divmod(remaining, 3600)
    minutes, secs = divmod(rem, 60)
    return f"{hours:02d}h{minutes:02d}m{secs:02d}s"


def _format_open_positions(trade_manager: TradeManager, marks: dict[CryptoPair, float]) -> str:
    positions = trade_manager.positions
    if not positions:
        return "none"
    parts = []
    for symbol, position in positions.items():
        mark = marks.get(symbol)
        if mark is None:
            parts.append(f"{symbol.value}:{position.side.value}")
            continue
        unrealized = (
            (mark - position.entry_price) * position.quantity
            if position.side == PositionSide.LONG
            else (position.entry_price - mark) * position.quantity
        )
        parts.append(
            f"{symbol.value} {position.side.value} mark={mark:.2f} uPnL={unrealized:+.2f}"
        )
    return " | ".join(parts)


def _log_watchboard(
    engine: IndicatorEngine,
    marks: dict[CryptoPair, float],
) -> None:
    logger.info(
        "── watchboard | {} permission + {} trigger (entry on new {} close) ──",
        PERMISSION_TIMEFRAME.value,
        TRIGGER_TIMEFRAME.value,
        TRIGGER_TIMEFRAME.value,
    )
    for symbol in TRADED_PAIRS:
        watch = describe_symbol_watch(
            engine,
            symbol,
            trigger_timeframe=TRIGGER_TIMEFRAME,
            permission_timeframe=PERMISSION_TIMEFRAME,
            mark=marks.get(symbol),
        )
        logger.info("  {}", watch.format_line())


async def run_live_stream(
    provider,
    event_bus: EventBus,
    trade_manager: TradeManager,
    risk_state: RiskState,
    engine: IndicatorEngine,
) -> None:
    logger.info(
        "live paper stream active | strategy v1 (HTF wick + RSI) | "
        "{} permission + {} trigger | entries on NEW {} closes | watchboard every {}s | ctrl+c to stop",
        PERMISSION_TIMEFRAME.value,
        TRIGGER_TIMEFRAME.value,
        TRIGGER_TIMEFRAME.value,
        settings.heartbeat_seconds,
    )

    last_closed: dict[CryptoPair, datetime] = {}
    poll_errors = 0

    while True:
        now = datetime.now(timezone.utc)
        marks: dict[CryptoPair, float] = {}
        new_closes = 0

        try:
            for symbol in TRADED_PAIRS:
                candles = await provider.get_historical_candles(
                    symbol,
                    TRIGGER_TIMEFRAME,
                    limit=3,
                )
                if len(candles) < 2:
                    continue

                closed, forming = candles[-2], candles[-1]
                marks[symbol] = forming.close

                await trade_manager.check_exits(forming)

                previous = last_closed.get(symbol)
                if previous is None:
                    last_closed[symbol] = closed.close_time
                    continue

                if closed.close_time > previous:
                    last_closed[symbol] = closed.close_time
                    new_closes += 1
                    logger.info(
                        "new closed candle | {} {} close={:.4f} @ {}",
                        closed.symbol.value,
                        closed.timeframe.value,
                        closed.close,
                        closed.close_time.isoformat(),
                    )
                    await event_bus.publish(CandleClosedEvent(candle=closed))

            poll_errors = 0
            logger.info(
                "heartbeat | alive | equity={:.2f} open={} | next_{}_close_in≈{} | positions: {}",
                risk_state.equity,
                len(trade_manager.positions),
                TRIGGER_TIMEFRAME.value,
                _next_close_eta(now),
                _format_open_positions(trade_manager, marks),
            )
            _log_watchboard(engine, marks)
            if new_closes == 0:
                logger.debug("no new {} closes — still watching markets", TRIGGER_TIMEFRAME.value)
        except Exception as exc:
            poll_errors += 1
            logger.error(
                "poll failed ({}/3) | {} — will retry",
                poll_errors,
                exc,
            )
            if poll_errors >= 3:
                logger.error(
                    "multiple poll failures — process is alive but Binance fetches are erroring"
                )

        await asyncio.sleep(settings.heartbeat_seconds)


async def main() -> None:
    backends = build_backends(settings)
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    register_strategy_indicators(engine)

    try:
        balance = await backends.exchange.get_balance()
        capital = balance if balance > 0 else settings.starting_capital
        risk_state = RiskState.from_capital(capital)
        limits = RiskLimits(default_leverage=settings.default_leverage)

        logger.info(
            "starting | backend={} capital={:.2f} pairs={} tfs={}",
            backends.name,
            capital,
            len(TRADED_PAIRS),
            [tf.value for tf in STRATEGY_TIMEFRAMES],
        )

        published = await publish_closed_candles(
            backends.provider,
            event_bus,
            TRADED_PAIRS,
            STRATEGY_TIMEFRAMES,
        )
        logger.info(
            "warmup done | candles={} | enabling strategy + paper execution",
            published,
        )

        SupportResistanceRSIStrategy(
            event_bus,
            engine,
            permission_timeframe=PERMISSION_TIMEFRAME,
            trigger_timeframe=TRIGGER_TIMEFRAME,
        )
        RiskGate(event_bus, risk_state, limits)
        trade_manager = TradeManager(
            event_bus,
            backends.exchange,
            engine,
            risk_state,
            execution_timeframe=TRIGGER_TIMEFRAME,
        )
        event_bus.subscribe(TradeOpenedEvent, on_trade_opened)
        event_bus.subscribe(TradeClosedEvent, on_trade_closed)

        if backends.name == "mock":
            logger.info("mock backend complete after warmup")
            return

        await run_live_stream(
            backends.provider,
            event_bus,
            trade_manager,
            risk_state,
            engine,
        )
    except asyncio.CancelledError:
        logger.info("shutting down")
        raise
    finally:
        await backends.cleanup()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        logger.info("stopped")

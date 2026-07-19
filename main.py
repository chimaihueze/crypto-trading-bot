import asyncio

from loguru import logger

from app.core.universe import STRATEGY_TIMEFRAMES, TRADED_PAIRS
from app.events.event_bus import EventBus
from app.events.trade_closed import TradeClosedEvent
from app.events.trade_opened import TradeOpenedEvent
from app.exchanges.mock_exchange import MockExchange
from app.indicators.ema import EMAIndicator
from app.indicators.engine import IndicatorEngine
from app.indicators.rsi import RSIIndicator
from app.market_data.mock_provider import MockMarketDataProvider
from app.market_data.pipeline import publish_closed_candles
from app.models.timestamp import Timeframe
from app.risk.gate import RiskGate
from app.risk.state import RiskState
from app.strategy.sr_rsi import SupportResistanceRSIStrategy
from app.trading.manager import TradeManager

CAPITAL = 10_000.0


async def on_trade_opened(event: TradeOpenedEvent) -> None:
    position = event.position
    logger.info(
        "opened | {} {} qty={:.6f} entry={:.4f} sl={:.4f} tp={:.4f}",
        position.symbol.value,
        position.side.value,
        position.quantity,
        position.entry_price,
        position.stop_loss,
        position.take_profit,
    )


async def on_trade_closed(event: TradeClosedEvent) -> None:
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
            if timeframe == Timeframe.HOUR_4:
                engine.register(symbol, timeframe, EMAIndicator(20))
                engine.register(symbol, timeframe, EMAIndicator(50))


async def main() -> None:
    event_bus = EventBus()
    engine = IndicatorEngine(event_bus)
    register_strategy_indicators(engine)

    risk_state = RiskState.from_capital(CAPITAL)
    exchange = MockExchange(starting_balance=CAPITAL)

    SupportResistanceRSIStrategy(event_bus, engine)
    RiskGate(event_bus, risk_state)
    TradeManager(event_bus, exchange, engine, risk_state)

    event_bus.subscribe(TradeOpenedEvent, on_trade_opened)
    event_bus.subscribe(TradeClosedEvent, on_trade_closed)

    published = await publish_closed_candles(
        MockMarketDataProvider(),
        event_bus,
        TRADED_PAIRS,
        STRATEGY_TIMEFRAMES,
    )
    logger.info(
        "published {} candles | open positions={} equity={:.2f}",
        published,
        risk_state.open_positions,
        risk_state.equity,
    )


if __name__ == "__main__":
    asyncio.run(main())

from datetime import datetime, timezone

from loguru import logger

from app.events.candle_closed import CandleClosedEvent
from app.events.event_bus import EventBus
from app.events.signal_approved import SignalApprovedEvent
from app.events.trade_closed import TradeClosedEvent
from app.events.trade_opened import TradeOpenedEvent
from app.exchanges.exchange import Exchange
from app.indicators.engine import IndicatorEngine
from app.models.enums import CryptoPair, OrderType, PositionSide
from app.models.order import Order
from app.models.position import Position
from app.models.timestamp import Timeframe
from app.risk.state import RiskState
from app.trading.levels import build_trade_plan


class TradeManager:
    def __init__(
        self,
        event_bus: EventBus,
        exchange: Exchange,
        indicator_engine: IndicatorEngine,
        risk_state: RiskState,
        *,
        execution_timeframe: Timeframe = Timeframe.HOUR_1,
        reward_ratio: float = 2.0,
    ):
        self._event_bus = event_bus
        self._exchange = exchange
        self._engine = indicator_engine
        self._risk_state = risk_state
        self._execution_timeframe = execution_timeframe
        self._reward_ratio = reward_ratio
        self._positions: dict[CryptoPair, Position] = {}

        self._event_bus.subscribe(SignalApprovedEvent, self.on_signal_approved)
        self._event_bus.subscribe(CandleClosedEvent, self.on_candle_closed)

    @property
    def positions(self) -> dict[CryptoPair, Position]:
        return dict(self._positions)

    async def on_signal_approved(self, event: SignalApprovedEvent) -> None:
        signal = event.signal
        try:
            await self._open_trade(event)
        except Exception as exc:
            logger.error(
                "trade open failed | {} {} | {}",
                signal.symbol.value,
                signal.signal.value,
                exc,
            )

    async def on_candle_closed(self, event: CandleClosedEvent) -> None:
        candle = event.candle
        if candle.timeframe != self._execution_timeframe:
            return

        await self.check_exits(candle)

    async def check_exits(self, candle) -> None:
        position = self._positions.get(candle.symbol)
        if position is None:
            return

        exit_price, reason = self._exit_trigger(position, candle.low, candle.high)
        if exit_price is None or reason is None:
            return

        await self._close_trade(position, exit_price, reason)

    async def _open_trade(self, event: SignalApprovedEvent) -> None:
        signal = event.signal
        if signal.symbol in self._positions:
            logger.info(
                "trade skipped | {} already open",
                signal.symbol.value,
            )
            return

        candles = self._engine.get_candles(signal.symbol, signal.timeframe)
        if not candles:
            candles = self._engine.get_candles(signal.symbol, self._execution_timeframe)
        plan = build_trade_plan(
            signal.signal,
            candles,
            event.risk_amount,
            structure_level=signal.structure_level,
            reward_ratio=self._reward_ratio,
        )
        if plan is None:
            logger.info(
                "trade skipped | {} | could not build SL/TP plan",
                signal.symbol.value,
            )
            return

        set_price = getattr(self._exchange, "set_market_price", None)
        if callable(set_price):
            set_price(signal.symbol, plan.entry_price)

        set_leverage = getattr(self._exchange, "set_leverage", None)
        if callable(set_leverage):
            await set_leverage(signal.symbol, event.leverage)

        order = Order(
            symbol=signal.symbol,
            side=plan.side,
            order_type=OrderType.MARKET,
            quantity=plan.quantity,
            created_at=datetime.now(timezone.utc),
        )
        result = await self._exchange.place_order(order)
        if not result.success:
            logger.error(
                "order rejected | {} | {}",
                signal.symbol.value,
                result.message or result.order.status.value,
            )
            return

        fill_price = result.order.executed_price or plan.entry_price
        position = Position(
            symbol=signal.symbol,
            side=plan.position_side,
            quantity=plan.quantity,
            entry_price=fill_price,
            stop_loss=plan.stop_loss,
            take_profit=plan.take_profit,
            leverage=event.leverage,
            opened_at=result.order.filled_at or datetime.now(timezone.utc),
        )
        self._positions[signal.symbol] = position
        self._risk_state.register_open(signal.symbol)

        await self._event_bus.publish(
            TradeOpenedEvent(position=position, order_id=result.order.id)
        )
        logger.info(
            "trade opened | {} {} qty={:.6f} entry={:.4f} sl={:.4f} tp={:.4f}",
            position.symbol.value,
            position.side.value,
            position.quantity,
            position.entry_price,
            position.stop_loss,
            position.take_profit,
        )

    async def _close_trade(
        self,
        position: Position,
        exit_price: float,
        reason: str,
    ) -> None:
        pnl = self._pnl(position, exit_price)
        self._positions.pop(position.symbol, None)
        self._risk_state.register_close(position.symbol, pnl)

        await self._event_bus.publish(
            TradeClosedEvent(
                position=position,
                exit_price=exit_price,
                pnl=pnl,
                reason=reason,
                symbol=position.symbol,
            )
        )
        logger.info(
            "trade closed | {} {} exit={:.4f} pnl={:.4f} | {}",
            position.symbol.value,
            position.side.value,
            exit_price,
            pnl,
            reason,
        )

    @staticmethod
    def _exit_trigger(
        position: Position,
        low: float,
        high: float,
    ) -> tuple[float | None, str | None]:
        if position.side == PositionSide.LONG:
            if low <= position.stop_loss:
                return position.stop_loss, "stop_loss"
            if high >= position.take_profit:
                return position.take_profit, "take_profit"
            return None, None

        if high >= position.stop_loss:
            return position.stop_loss, "stop_loss"
        if low <= position.take_profit:
            return position.take_profit, "take_profit"
        return None, None

    @staticmethod
    def _pnl(position: Position, exit_price: float) -> float:
        if position.side == PositionSide.LONG:
            return (exit_price - position.entry_price) * position.quantity
        return (position.entry_price - exit_price) * position.quantity

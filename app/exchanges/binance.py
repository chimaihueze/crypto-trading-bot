from typing import Literal, cast

import ccxt.async_support as ccxt
from loguru import logger

from app.exchanges.exchange import Exchange
from app.exchanges.order_mapping import map_ccxt_order
from app.exchanges.symbols import to_ccxt_symbol
from app.models.enums import OrderStatus, OrderType, CryptoPair
from app.models.exceptions import OrderNotFoundError
from app.models.order import Order
from app.models.results import OrderExecutionResult


class BinanceExchange(Exchange):
    """Binance adapter via ccxt. Defaults to USDT-M futures + isolated margin."""

    def __init__(
        self,
        api_key: str,
        secret: str,
        *,
        testnet: bool = True,
        default_type: str = "future",
        margin_mode: str = "isolated",
        client: ccxt.binance | None = None,
    ):
        self._owns_client = client is None
        self._client = client or ccxt.binance(
            {
                "apiKey": api_key,
                "secret": secret,
                "enableRateLimit": True,
                "options": {
                    "defaultType": default_type,
                    "defaultMarginMode": margin_mode,
                    "marginMode": margin_mode,
                },
            }
        )
        if testnet and self._owns_client:
            self._client.set_sandbox_mode(True)
        self._order_symbols: dict[str, CryptoPair] = {}

    async def close(self) -> None:
        if self._owns_client:
            await self._client.close()

    async def get_balance(self) -> float:
        balance = await self._client.fetch_balance()
        usdt = balance.get("USDT") or {}
        free = usdt.get("free")
        if free is None:
            total = balance.get("total") or {}
            free = total.get("USDT", 0.0)
        return float(free or 0.0)

    async def place_order(self, order: Order) -> OrderExecutionResult:
        if order.quantity <= 0:
            raise ValueError("Quantity must be greater than zero")
        if order.order_type == OrderType.LIMIT and order.requested_price is None:
            raise ValueError("Limit orders require a price")

        symbol = to_ccxt_symbol(order.symbol)
        order_type = cast(
            Literal["market", "limit"],
            order.order_type.value.lower(),
        )
        side = cast(Literal["buy", "sell"], order.side.value.lower())

        try:
            raw = await self._client.create_order(
                symbol,
                order_type,
                side,
                order.quantity,
                order.requested_price,
            )
        except ccxt.BaseError as exc:
            order.status = OrderStatus.REJECTED
            logger.error("binance place_order failed | {} | {}", order.symbol.value, exc)
            return OrderExecutionResult(
                success=False,
                order=order,
                message=str(exc),
            )

        mapped = map_ccxt_order(raw, fallback=order)
        if mapped.id:
            self._order_symbols[mapped.id] = mapped.symbol

        approved = mapped.status != OrderStatus.REJECTED
        return OrderExecutionResult(
            success=approved,
            order=mapped,
            exchange_order_id=mapped.id,
            message=None if approved else "order rejected",
        )

    async def cancel_order(self, order_id: str) -> Order:
        symbol = self._require_symbol(order_id)
        raw = await self._client.cancel_order(order_id, to_ccxt_symbol(symbol))
        return map_ccxt_order(raw)

    async def get_order(self, order_id: str) -> Order:
        symbol = self._require_symbol(order_id)
        raw = await self._client.fetch_order(order_id, to_ccxt_symbol(symbol))
        return map_ccxt_order(raw)

    async def get_open_orders(self) -> list[Order]:
        raw_orders = await self._client.fetch_open_orders()
        orders = [map_ccxt_order(raw) for raw in raw_orders]
        for order in orders:
            if order.id:
                self._order_symbols[order.id] = order.symbol
        return orders

    async def get_order_by_status(self, status: OrderStatus) -> list[Order]:
        if status == OrderStatus.PENDING:
            return await self.get_open_orders()

        raw_orders = await self._client.fetch_orders()
        orders = [map_ccxt_order(raw) for raw in raw_orders]
        return [order for order in orders if order.status == status]

    def _require_symbol(self, order_id: str) -> CryptoPair:
        symbol = self._order_symbols.get(order_id)
        if symbol is None:
            raise OrderNotFoundError(f"Order {order_id} not found in local cache")
        return symbol

    async def set_leverage(self, symbol: CryptoPair, leverage: int) -> None:
        ccxt_symbol = to_ccxt_symbol(symbol)
        try:
            await self._client.set_margin_mode("isolated", ccxt_symbol)
        except ccxt.BaseError as exc:
            # Already-isolated (or unsupported) is fine to continue.
            logger.debug("binance set_margin_mode skipped | {} | {}", symbol.value, exc)

        await self._client.set_leverage(leverage, ccxt_symbol)

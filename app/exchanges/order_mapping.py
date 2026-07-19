from collections.abc import Mapping
from datetime import datetime, timezone
from typing import Any

from ccxt.base.types import Order as CcxtOrder

from app.exchanges.symbols import from_ccxt_symbol
from app.models.enums import CryptoPair, OrderSide, OrderStatus, OrderType
from app.models.order import Order

_STATUS_MAP = {
    "open": OrderStatus.PENDING,
    "new": OrderStatus.PENDING,
    "closed": OrderStatus.FILLED,
    "filled": OrderStatus.FILLED,
    "canceled": OrderStatus.CANCELLED,
    "cancelled": OrderStatus.CANCELLED,
    "expired": OrderStatus.CANCELLED,
    "rejected": OrderStatus.REJECTED,
}


def map_ccxt_order(raw: CcxtOrder | Mapping[str, Any], fallback: Order | None = None,) -> Order:
    status = _status(raw)
    price = raw.get("price")
    return Order(
        id=_order_id(raw, fallback),
        symbol=_symbol(raw, fallback),
        side=_side(raw, fallback),
        order_type=_order_type(raw, fallback),
        quantity=_quantity(raw, fallback),
        requested_price=_requested_price(price, fallback),
        executed_price=_executed_price(raw.get("average"), price),
        status=status,
        created_at=_created_at(raw.get("timestamp"), fallback),
        filled_at=_filled_at(
            raw.get("lastTradeTimestamp"),
            raw.get("timestamp"),
            status,
        ),
    )


def _status(raw: Mapping[str, Any]) -> OrderStatus:
    value = raw.get("status")
    if not isinstance(value, str):
        return OrderStatus.PENDING
    return _STATUS_MAP.get(value.lower(), OrderStatus.PENDING)


def _symbol(raw: Mapping[str, Any], fallback: Order | None) -> CryptoPair:
    symbol_raw = raw.get("symbol")
    if isinstance(symbol_raw, str) and symbol_raw:
        return from_ccxt_symbol(symbol_raw)
    if fallback is not None:
        return fallback.symbol
    raise ValueError("order response missing symbol")


def _side(raw: Mapping[str, Any], fallback: Order | None) -> OrderSide:
    raw_side = raw.get("side")
    if isinstance(raw_side, str):
        return OrderSide(raw_side.upper())
    if fallback is not None:
        return fallback.side
    return OrderSide.BUY


def _order_type(raw: Mapping[str, Any], fallback: Order | None) -> OrderType:
    raw_type = raw.get("type")
    if isinstance(raw_type, str):
        return OrderType(raw_type.upper())
    if fallback is not None:
        return fallback.order_type
    return OrderType.MARKET


def _created_at(created: Any, fallback: Order | None) -> datetime:
    if created:
        return datetime.fromtimestamp(int(created) / 1000, tz=timezone.utc)
    if fallback is not None:
        return fallback.created_at
    return datetime.now(timezone.utc)


def _filled_at(
    filled: Any,
    created: Any,
    status: OrderStatus,
) -> datetime | None:
    timestamp = filled
    if timestamp is None and status == OrderStatus.FILLED:
        timestamp = created
    if timestamp is None:
        return None
    return datetime.fromtimestamp(int(timestamp) / 1000, tz=timezone.utc)


def _as_float(value: object) -> float:
    if isinstance(value, bool):
        raise TypeError("boolean is not a numeric amount")
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        return float(value)
    raise TypeError(f"cannot convert {type(value).__name__} to float")


def _executed_price(average: object, price: object) -> float | None:
    if average not in (None, 0):
        return _as_float(average)
    if price not in (None, 0):
        return _as_float(price)
    return None


def _order_id(raw: Mapping[str, Any], fallback: Order | None) -> str | None:
    if raw.get("id") is not None:
        return str(raw["id"])
    if fallback is not None:
        return fallback.id
    return None


def _quantity(raw: Mapping[str, Any], fallback: Order | None) -> float:
    amount = raw.get("amount")
    if amount is not None:
        return _as_float(amount)
    if fallback is not None:
        return fallback.quantity
    return 0.0


def _requested_price(price: object, fallback: Order | None) -> float | None:
    if price not in (None, 0):
        return _as_float(price)
    if fallback is not None:
        return fallback.requested_price
    return None

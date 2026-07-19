from app.models.enums import CryptoPair


def to_ccxt_symbol(pair: CryptoPair) -> str:
    value = pair.value
    if not value.endswith("USDT"):
        raise ValueError(f"unsupported pair format: {value}")
    base = value[: -len("USDT")]
    return f"{base}/USDT"


def from_ccxt_symbol(symbol: str) -> CryptoPair:
    # Spot: BTC/USDT  |  USDT-M futures: BTC/USDT:USDT
    base = symbol.split(":", maxsplit=1)[0].replace("/", "").upper()
    return CryptoPair(base)

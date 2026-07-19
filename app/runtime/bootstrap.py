from collections.abc import Awaitable, Callable
from dataclasses import dataclass

import asyncio

from loguru import logger

from app.core.config import Settings, settings
from app.exchanges.binance import BinanceExchange
from app.exchanges.exchange import Exchange
from app.exchanges.mock_exchange import MockExchange
from app.market_data.binance_provider import BinanceMarketDataProvider
from app.market_data.mock_provider import MockMarketDataProvider
from app.market_data.provider import MarketDataProvider

Cleanup = Callable[[], Awaitable[None]]
BackendName = str


@dataclass(frozen=True)
class Backends:
    name: BackendName
    exchange: Exchange
    provider: MarketDataProvider
    cleanup: Cleanup


def resolve_backend_name(config: Settings = settings) -> BackendName:
    if config.exchange_backend == "auto":
        return "paper"
    return config.exchange_backend


def build_backends(config: Settings = settings) -> Backends:
    backend = resolve_backend_name(config)

    if backend == "binance":
        return _build_binance(config)
    if backend == "paper":
        return _build_paper(config)
    return _build_mock(config)


def _build_binance(config: Settings) -> Backends:
    if not (config.binance_api_key and config.binance_secret_key):
        raise ValueError(
            "exchange_backend=binance requires BINANCE_API_KEY and BINANCE_SECRET_KEY"
        )

    logger.info(
        "using binance LIVE trading | testnet={} type={} margin={}",
        config.binance_testnet,
        config.binance_default_type,
        config.binance_margin_mode,
    )
    exchange = BinanceExchange(
        config.binance_api_key,
        config.binance_secret_key,
        testnet=config.binance_testnet,
        default_type=config.binance_default_type,
        margin_mode=config.binance_margin_mode,
    )
    provider = BinanceMarketDataProvider(
        api_key=config.binance_api_key,
        secret=config.binance_secret_key,
        testnet=config.binance_testnet,
        default_type=config.binance_default_type,
    )

    async def cleanup() -> None:
        await exchange.close()
        await provider.close()

    return Backends(
        name="binance",
        exchange=exchange,
        provider=provider,
        cleanup=cleanup,
    )


def _build_paper(config: Settings) -> Backends:
    # Live public Binance candles; fills stay on the mock exchange.
    # Do not attach API keys here — invalid keys break public OHLCV fetches.
    logger.info(
        "using PAPER trading | binance market data (mainnet) + simulated fills | type={}",
        config.binance_default_type,
    )
    provider = BinanceMarketDataProvider(
        api_key="",
        secret="",
        testnet=False,
        default_type=config.binance_default_type,
    )
    exchange = MockExchange(starting_balance=config.starting_capital)

    async def cleanup() -> None:
        await provider.close()

    return Backends(
        name="paper",
        exchange=exchange,
        provider=provider,
        cleanup=cleanup,
    )


def _build_mock(config: Settings) -> Backends:
    logger.info("using mock backend")
    exchange = MockExchange(starting_balance=config.starting_capital)
    provider = MockMarketDataProvider()

    return Backends(
        name="mock",
        exchange=exchange,
        provider=provider,
        cleanup=lambda: asyncio.sleep(0),
    )

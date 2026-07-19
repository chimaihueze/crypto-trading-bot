from app.core.config import Settings
from app.exchanges.binance import BinanceExchange
from app.exchanges.mock_exchange import MockExchange
from app.market_data.binance_provider import BinanceMarketDataProvider
from app.market_data.mock_provider import MockMarketDataProvider
from app.runtime.bootstrap import build_backends, resolve_backend_name


def test_default_and_auto_resolve_to_paper():
    assert resolve_backend_name(Settings(exchange_backend="auto")) == "paper"
    assert resolve_backend_name(Settings(exchange_backend="paper")) == "paper"


def test_paper_uses_binance_data_and_mock_fills():
    backends = build_backends(Settings(exchange_backend="paper"))
    assert backends.name == "paper"
    assert isinstance(backends.exchange, MockExchange)
    assert isinstance(backends.provider, BinanceMarketDataProvider)


def test_binance_live_requires_keys():
    try:
        build_backends(
            Settings(
                exchange_backend="binance",
                binance_api_key="",
                binance_secret_key="",
            )
        )
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "BINANCE_API_KEY" in str(exc)


def test_binance_live_with_keys():
    backends = build_backends(
        Settings(
            exchange_backend="binance",
            binance_api_key="key",
            binance_secret_key="secret",
            binance_testnet=True,
        )
    )
    assert backends.name == "binance"
    assert isinstance(backends.exchange, BinanceExchange)
    assert isinstance(backends.provider, BinanceMarketDataProvider)


def test_mock_backend_forced():
    backends = build_backends(
        Settings(
            exchange_backend="mock",
            binance_api_key="key",
            binance_secret_key="secret",
        )
    )
    assert backends.name == "mock"
    assert isinstance(backends.exchange, MockExchange)
    assert isinstance(backends.provider, MockMarketDataProvider)

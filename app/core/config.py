from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_env: str = "development"

    database_url: str = "sqlite:///./bot.db"
    # paper = live Binance market data + simulated fills (no real orders)
    # binance = real/testnet exchange orders
    # mock = fully simulated data + fills
    exchange_backend: Literal["auto", "paper", "mock", "binance"] = "paper"
    starting_capital: float = 10_000.0
    # How often to print live watch metrics.
    heartbeat_seconds: float = 60.0
    # 1d grants permission; 4h fires the entry when it confirms at HTF structure.
    permission_timeframe: Literal["1d"] = "1d"
    trigger_timeframe: Literal["1h", "4h", "1d"] = "4h"
    execution_timeframe: Literal["1h", "4h", "1d"] = "4h"

    binance_api_key: str = ""
    binance_secret_key: str = ""
    binance_testnet: bool = True
    binance_default_type: Literal["spot", "future"] = "future"
    binance_margin_mode: Literal["isolated", "cross"] = "isolated"

    default_risk: float = 0.01
    default_leverage: int = 3

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()

"""Application configuration management."""

from pathlib import Path
from typing import Literal
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )

    # Application
    app_env: Literal["development", "staging", "production"] = "development"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Database
    database_url: str = "sqlite:///./ai_trading.db"
    database_echo: bool = False

    # Redis
    redis_url: str = "redis://localhost:6379/0"

    # DeepSeek AI
    deepseek_api_key: str = ""
    deepseek_api_base_url: str = "https://api.deepseek.com/v1"
    deepseek_model: str = "deepseek-chat"
    deepseek_reasoner_model: str = "deepseek-reasoner"

    # HyperLiquid Configuration
    hyperliquid_private_key: str = ""  # Main wallet private key (from MetaMask)
    hyperliquid_network: Literal["mainnet", "testnet", "local"] = "testnet"

    # Trading Configuration
    trading_enabled: bool = False
    trading_coins: str = "BTC,ETH,SOL"  # Comma-separated list of coins to trade
    short_interval: str = "3m"  # Short timeframe for intraday (1m, 3m, 5m, 15m)
    long_interval: str = "4h"  # Long timeframe for context (1h, 4h, 1d)
    max_position_size: float = 10000.0  # Max position size in USD
    max_total_position: float = 50000.0  # Max total exposure in USD
    max_leverage: int = 50  # Max leverage (AI chooses optimal within limit)
    default_slippage: float = 1.0  # Default slippage tolerance in %
    order_rate_limit: int = 2  # Max requests per second to HyperLiquid API

    # Risk Management (Hard Limits - AI controls everything else)
    max_daily_loss: float = 10000.0  # Emergency stop in USD
    max_daily_loss_percentage: float = 10.0  # Emergency stop in %

    # Logging
    log_level: str = "INFO"
    log_file: str = "logs/trading.log"

    # Security
    api_secret_key: str = "change-me-in-production"
    api_algorithm: str = "HS256"
    api_access_token_expire_minutes: int = 30

    @property
    def is_production(self) -> bool:
        """Check if running in production."""
        return self.app_env == "production"

    @property
    def is_development(self) -> bool:
        """Check if running in development."""
        return self.app_env == "development"

    @property
    def hyperliquid_api_url(self) -> str:
        """Get HyperLiquid API URL based on network."""
        urls = {
            "mainnet": "https://api.hyperliquid.xyz",
            "testnet": "https://api.hyperliquid-testnet.xyz",
            "local": "http://localhost:3001",
        }
        return urls[self.hyperliquid_network]

    @property
    def base_dir(self) -> Path:
        """Get project base directory."""
        return Path(__file__).parent.parent.parent

    @property
    def get_trading_coins(self) -> list[str]:
        """Get list of coins to trade."""
        return [coin.strip() for coin in self.trading_coins.split(",") if coin.strip()]

    def get_deepseek_llm(self):
        """Get DeepSeek LLM instance for standard agents."""
        from crewai import LLM
        return LLM(
            model=f"openai/{self.deepseek_model}",
            api_key=self.deepseek_api_key,
            base_url=self.deepseek_api_base_url,
        )

    def get_deepseek_reasoner_llm(self):
        """Get DeepSeek Reasoner LLM instance for strategy agent."""
        from crewai import LLM
        return LLM(
            model=f"openai/{self.deepseek_reasoner_model}",
            api_key=self.deepseek_api_key,
            base_url=self.deepseek_api_base_url,
        )


# Global settings instance
settings = Settings()

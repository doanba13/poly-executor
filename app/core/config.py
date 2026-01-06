import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # Core API Secrets
    PRIVATE_KEY: str
    POLYMARKET_API_KEY: str
    POLYMARKET_API_SECRET: str
    POLYMARKET_API_PASSPHRASE: str
    
    # Database
    DATABASE_URL: str
    
    # App Config
    PAPER_TRADE: bool = False
    CHAIN_ID: int = 137
    HOST: str = "https://clob.polymarket.com"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()

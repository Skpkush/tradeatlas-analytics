"""Configuration settings for TradeAtlas ingestion."""

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    tradeatlas_env: str = "local"
    tradeatlas_data_dir: Path = Path("data")
    tradeatlas_bronze_dir: Path = Path("data/bronze")
    tradeatlas_duckdb_path: Path = Path("data/warehouse/tradeatlas.duckdb")

    # UN Comtrade API v1
    comtrade_subscription_key: str = ""
    comtrade_use_public_preview: bool = True
    comtrade_public_base_url: str = "https://comtradeapi.un.org/public/v1/preview/C"
    comtrade_subscription_base_url: str = "https://comtradeapi.un.org/data/v1/get/C"
    comtrade_public_da_url: str = "https://comtradeapi.un.org/public/v1/getDa/C"

    # World Bank Commodity Markets ("Pink Sheet") — dynamically discovered on each run
    worldbank_commodity_markets_page_url: str = (
        "https://www.worldbank.org/en/research/commodity-markets"
    )
    worldbank_pink_sheet_url: str = ""  # Optional override; empty => dynamic discovery
    worldbank_max_stale_months: int = 2

    # UNSD HS2017 (H5) <-> HS2022 (H6) Correspondence Table
    hs_correspondence_url: str = (
        "https://unstats.un.org/unsd/classifications/Econ/tables/"
        "HS2022toHS2017ConversionAndCorrelationTables.xlsx"
    )

    # IMF PortWatch ArcGIS FeatureServer
    portwatch_base_url: str = (
        "https://services9.arcgis.com/weJ1QsnbMYJlCHdG/arcgis/rest/services"
    )

    # HTTP & Retry settings
    http_timeout_seconds: float = 60.0
    http_max_retries: int = 3


def get_settings() -> Settings:
    return Settings()

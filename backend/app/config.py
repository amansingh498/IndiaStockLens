from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[1]


class Settings(BaseSettings):
    gemini_api_key: str | None = None
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cors_origin_regex: str | None = r"^https?://(localhost|127\.0\.0\.1):\d+$"
    cache_ttl_seconds: int = 900
    request_timeout_seconds: float = 45.0
    quote_source_timeout_seconds: float = 35.0
    optional_source_timeout_seconds: float = 45.0
    analyze_timeout_seconds: float = 55.0
    enable_gemini: bool = False
    gemini_model: str = "gemini-3.5-flash-lite"
    agent_max_steps: int = 5
    database_url: str = "postgresql+asyncpg://indiastocklens:localdev@localhost:5433/indiastocklens"
    embedding_model: str = "gemini-embedding-001"
    embedding_dimensions: int = 768
    rag_chunk_size: int = 1000
    rag_chunk_overlap: int = 150
    rag_top_k: int = 5
    odata_service_url: str = "https://services.odata.org/V4/Northwind/Northwind.svc"

    def get_cors_origins(self) -> list[str]:
        origins = [origin.strip().rstrip("/") for origin in self.cors_origins.split(",")]
        return [origin for origin in origins if origin]

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()

from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_name: str = "APEX API"
    database_url: str = "postgresql+psycopg://apex:apex@localhost:5432/apex"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/1"
    celery_result_backend: str = "redis://localhost:6379/2"

    anthropic_api_key: str = ""
    openai_api_key: str = ""
    perplexity_api_key: str = ""
    xai_api_key: str = ""

    apex_api_key: str = ""
    # When true, POST /api/settings/runtime-llm-keys stores keys in process memory (dev / trusted networks only).
    allow_runtime_llm_keys: bool = False
    # When true, optional headers X-Client-*-Key on each request override env (keys stay in the browser + localStorage).
    allow_client_llm_headers: bool = True
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"

    pinecone_api_key: str = ""
    pinecone_environment: str = ""
    pinecone_index_name: str = "apex-memory"

    intelligence_cache_ttl_seconds: int = 86400
    # Cap how many companies the daily Celery job refreshes (cost control).
    intelligence_daily_refresh_max_companies: int = 100
    ai_daily_cost_alert_usd: float = 20.0

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()

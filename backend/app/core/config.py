from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
import yaml
from pydantic_settings import BaseSettings


PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_SQLITE_URL = f"sqlite:///{(PROJECT_ROOT / 'backend' / 'storage' / 'ats.db').as_posix()}"


def normalize_database_url(raw_url: str | None) -> str:
    """Normalize PostgreSQL URLs to SQLAlchemy psycopg3 driver; fallback to local SQLite if unset."""
    url = (raw_url or "").strip()
    if not url:
        return DEFAULT_SQLITE_URL
    if url.startswith("postgres://"):
        return "postgresql+psycopg://" + url[len("postgres://"):]
    if url.startswith("postgresql://") and "+psycopg" not in url.split("://", 1)[0]:
        return "postgresql+psycopg://" + url[len("postgresql://"):]
    return url


class Settings(BaseSettings):
    app_name: str = "Agentic ATS"
    api_prefix: str = "/api/v1"
    secret_key: str = "dev-agentic-ats-local-secret-key-change-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_minutes: int = 60 * 24 * 7

    database_url: str = DEFAULT_SQLITE_URL
    storage_dir: Path = PROJECT_ROOT / "backend" / "storage"
    uploads_dir: Path = PROJECT_ROOT / "backend" / "storage" / "uploads"
    indexes_dir: Path = PROJECT_ROOT / "backend" / "storage" / "indexes"
    models_cache_dir: Path = PROJECT_ROOT / "models_cache"

    seed_data_dir: Path = PROJECT_ROOT / "data" / "ats_seed_data"
    taxonomy_path: Path = PROJECT_ROOT / "data" / "taxonomy" / "skills.yaml"
    scoring_config_path: Path = PROJECT_ROOT / "config" / "scoring.yaml"
    eval_results_dir: Path = PROJECT_ROOT / "eval" / "results"

    # Toggle to force offline/fallback models cleanly during tests or low-resource runs
    use_fallback_models: bool = False
    offline_only: bool = True

    # Optional pluggable AI provider for advisory agents
    llm_provider: str = "auto"  # auto | ollama | openai | gemini | fallback
    llm_model: str = "llama3.2"
    llm_base_url: str | None = None
    llm_api_key: str | None = None

    # Optional outbound email (SMTP) & webhook alerts
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "talentos@localhost"
    webhook_url: str | None = None

    # Market & Governance settings
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    retention_days: int = 365

    model_config = {"env_prefix": "ATS_"}

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
    # Support standard DATABASE_URL (instructor / Render / Neon / Supabase) with SQLite fallback when unset
    env_db_url = os.environ.get("ATS_DATABASE_URL") or os.environ.get("DATABASE_URL")
    settings.database_url = normalize_database_url(env_db_url or settings.database_url)
    settings.storage_dir.mkdir(parents=True, exist_ok=True)
    settings.uploads_dir.mkdir(parents=True, exist_ok=True)
    settings.indexes_dir.mkdir(parents=True, exist_ok=True)
    settings.models_cache_dir.mkdir(parents=True, exist_ok=True)
    return settings


@lru_cache(maxsize=1)
def load_scoring_config() -> dict:
    with open(get_settings().scoring_config_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)


@lru_cache(maxsize=1)
def load_skills_taxonomy() -> dict:
    with open(get_settings().taxonomy_path, "r", encoding="utf-8") as f:
        return yaml.safe_load(f)

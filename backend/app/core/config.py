from __future__ import annotations

from pathlib import Path
from functools import lru_cache
import yaml
from pydantic_settings import BaseSettings


PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "Agentic ATS"
    api_prefix: str = "/api/v1"
    secret_key: str = "dev-agentic-ats-local-secret-key-change-in-prod"
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 120
    refresh_token_expire_minutes: int = 60 * 24 * 7

    database_url: str = f"sqlite:///{(PROJECT_ROOT / 'backend' / 'storage' / 'ats.db').as_posix()}"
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

    # Optional pluggable AI provider for advisory agents (Interviewer, RecruiterBrief, JDAdvisor)
    llm_provider: str = "auto"  # auto | ollama | openai | gemini | fallback
    llm_model: str = "llama3.2"
    llm_base_url: str | None = None
    llm_api_key: str | None = None

    # Optional outbound email (SMTP) & webhook alerts (offline local-outbox fallback when unset)
    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_user: str | None = None
    smtp_password: str | None = None
    smtp_from: str = "talentos@localhost"
    webhook_url: str | None = None

    model_config = {"env_prefix": "ATS_"}


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    settings = Settings()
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

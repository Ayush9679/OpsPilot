from pathlib import Path
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]

load_dotenv(ROOT_DIR / ".env")


class Settings(BaseSettings):

    app_name: str = "OpsPilot"
    app_env: str = "development"

    groq_api_key: SecretStr
    groq_model: str = "openai/gpt-oss-20b"

    langsmith_tracing: bool = True
    langsmith_api_key: SecretStr
    langsmith_project: str = "opspilot-development"

    model_config = SettingsConfigDict(
        extra="ignore"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
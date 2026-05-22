from pathlib import Path

from dotenv import load_dotenv
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_FILE = BASE_DIR / ".env"

load_dotenv(ENV_FILE)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ENV_FILE),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    news_api_key: str = ""
    ai_provider: str = "gemini"
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    max_articles: int = 3

    @staticmethod
    def _is_real_key(value: str) -> bool:
        key = value.strip()
        if not key:
            return False
        lowered = key.lower()
        if "your_" in lowered or lowered.endswith("_here"):
            return False
        return True

    @property
    def news_configured(self) -> bool:
        return self._is_real_key(self.news_api_key)

    @property
    def gemini_configured(self) -> bool:
        return self._is_real_key(self.gemini_api_key)

    @property
    def anthropic_configured(self) -> bool:
        return self._is_real_key(self.anthropic_api_key)

    @property
    def ai_provider_normalized(self) -> str:
        provider = self.ai_provider.strip().lower()
        return provider if provider in ("gemini", "anthropic") else "gemini"

    @property
    def ai_configured(self) -> bool:
        if self.ai_provider_normalized == "anthropic":
            return self.anthropic_configured
        return self.gemini_configured


settings = Settings()

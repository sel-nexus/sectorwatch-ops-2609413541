"""Load environment-specific service settings."""

from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url


class Settings(BaseSettings):
    """Define the service's explicit environment contract."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    DATABASE_URL: str
    DB_NAME: str = Field(min_length=1)
    JWT_SECRET: str = Field(min_length=24)
    TOKEN_EXPIRE_MINUTES: int = Field(default=60, ge=1)
    CORS_ORIGINS: str = "http://localhost:5173"
    SEED_ON_STARTUP: bool = False
    DEMO_PASSWORD: str = Field(min_length=8, max_length=72)

    @property
    def database_url(self) -> str:
        """Select the configured application database without logging credentials."""
        return make_url(self.DATABASE_URL).set(database=self.DB_NAME).render_as_string(hide_password=False)

    @property
    def origins(self) -> list[str]:
        """Return the explicitly allowed browser origins."""
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    """Reuse validated process configuration."""
    return Settings()

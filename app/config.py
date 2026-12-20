"""Settings, read from environment variables or a local .env file."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # The default matches compose.yaml. A deployed app must set DATABASE_URL.
    database_url: str = "postgresql+psycopg://places:places@localhost:5432/places"


settings = Settings()

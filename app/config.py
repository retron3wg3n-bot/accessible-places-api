"""Settings, read from environment variables or a local .env file."""

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # The default matches compose.yaml. A deployed app must set DATABASE_URL.
    database_url: str = "postgresql+psycopg://places:places@localhost:5432/places"

    # Signs login tokens. Anyone who has it can log in as anyone, so there is no default: the app
    # won't start without it. Create one with: openssl rand -hex 32
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_minutes: int = Field(default=30, ge=1)

    # The header in which a hosting company's proxy puts the visitor's address, such as
    # Fly-Client-IP. Only set it if the proxy always replaces whatever a visitor sends in it.
    client_ip_header: str | None = None

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, url: str) -> str:
        """Hosting companies give out postgresql:// addresses. SQLAlchemy needs the driver too."""
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url.removeprefix(prefix)
        return url


settings = Settings()

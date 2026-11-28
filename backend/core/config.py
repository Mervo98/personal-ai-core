from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file="/opt/cyber-ai/.env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Personal AI Core"
    app_version: str = "0.1.0"
    app_env: str = "development"
    log_level: str = "INFO"
    api_host: str = "127.0.0.1"
    api_port: int = 8765
    app_secret_key: SecretStr
    database_url: str | None = None


settings = Settings()

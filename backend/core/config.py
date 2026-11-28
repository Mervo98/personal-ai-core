from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

# Noms de rôles PostgreSQL attendus (cf. ARCHITECTURE.md §3).
API_ROLE = "personal_ai_user"
MIGRATOR_ROLE = "personal_ai_migrator"


class Settings(BaseSettings):
    """Configuration centrale.

    Les URL de connexion et les clés sont des SecretStr : elles n'apparaissent
    jamais dans un repr(), un log ou une trace d'exception.
    """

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

    # Rôle de l'API (DML uniquement, soumis à la RLS).
    database_url: SecretStr | None = None
    # Rôle des migrations (propriétaire du schéma). Jamais utilisé par l'API.
    migration_database_url: SecretStr | None = None

    # Chiffrement applicatif (AES-256-GCM) : 32 octets encodés en base64 urlsafe.
    data_encryption_key: SecretStr | None = None
    data_encryption_key_version: int = 1


settings = Settings()

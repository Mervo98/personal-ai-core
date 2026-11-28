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

    # Embeddings (ARCHITECTURE.md §12-13). Valeurs non secrètes.
    embedding_provider: str = "http"  # http | sentence_transformers | hashing (tests) | none
    embedding_model_name: str = "BAAI/bge-m3@5617a9f"
    embedding_model_path: str = "/opt/cyber-ai/models/registry/bge-m3"
    embedder_url: str = "http://127.0.0.1:8766"
    embedder_threads: int = 4

    storage_dir: str = "/opt/cyber-ai/storage"


settings = Settings()


def embedder_token() -> str:
    """Jeton partagé API ↔ worker d'embeddings, dérivé de APP_SECRET_KEY."""
    import hashlib
    import hmac

    return hmac.new(
        settings.app_secret_key.get_secret_value().encode(), b"personal-ai-core/embedder/v1", hashlib.sha256
    ).hexdigest()

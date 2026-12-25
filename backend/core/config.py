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

    # Modèle de langage (ARCHITECTURE.md §15) : serveur compatible OpenAI.
    llm_url: str = "http://127.0.0.1:8767"
    llm_model_name: str = "Qwen3.5-9B-Q4_K_M@3885219"
    llm_max_tokens: int = 1200
    llm_temperature: float = 0.3
    llm_timeout_seconds: float = 180.0
    chat_context_chunks: int = 4
    # Pertinence minimale (similarité cosinus bge-m3) pour transmettre un fragment.
    # Calibré le 28/11/2026 : hors sujet 0,30-0,42, pertinent 0,41-0,62.
    chat_min_score: float = 0.40
    chat_min_score_short: float = 0.45  # questions de 3 mots ou moins (« ça va ? »)
    chat_history_messages: int = 4

    storage_dir: str = "/opt/cyber-ai/storage"

    # Recherche web (optionnel) : clé API Brave Search (gratuite, 2000 req/mois).
    # Si absente, web.search tente DuckDuckGo en best-effort.
    brave_api_key: SecretStr | None = None

    # Collecte IOC (optionnel) : Auth-Key abuse.ch (gratuite, compte requis depuis
    # le 21/10/2026). Si absente, les connecteurs URLhaus/ThreatFox sont ignores.
    abuse_ch_auth_key: SecretStr | None = None


settings = Settings()


def _derived_token(purpose: bytes) -> str:
    import hashlib
    import hmac

    return hmac.new(settings.app_secret_key.get_secret_value().encode(), purpose, hashlib.sha256).hexdigest()


def embedder_token() -> str:
    """Jeton partagé API ↔ worker d'embeddings, dérivé de APP_SECRET_KEY."""
    return _derived_token(b"personal-ai-core/embedder/v1")


def llm_token() -> str:
    """Jeton partagé API ↔ serveur LLM, dérivé de APP_SECRET_KEY."""
    return _derived_token(b"personal-ai-core/llm/v1")

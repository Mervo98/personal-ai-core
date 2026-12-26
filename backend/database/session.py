"""Sessions SQLAlchemy de l'API.

Règles (ARCHITECTURE.md §4) :
- l'API se connecte uniquement avec le rôle personal_ai_user (DATABASE_URL) ;
- toute requête métier passe par `user_session(user_id)`, qui positionne
  `app.user_id` pour la transaction (SET LOCAL) : la RLS filtre ensuite ;
- un moteur qui se connecterait avec le rôle de migration ou un superuser
  est refusé dès la première connexion.
"""
from collections.abc import Iterator
from contextlib import contextmanager
from functools import lru_cache
from uuid import UUID

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from core.config import API_ROLE, settings
from database.urls import describe, to_sqlalchemy_url


class ForbiddenDatabaseRole(RuntimeError):
    pass


def _guard_role(dbapi_connection, _record) -> None:
    with dbapi_connection.cursor() as cur:
        cur.execute(
            "select current_user, r.rolsuper, r.rolbypassrls "
            "from pg_roles r where r.rolname = current_user"
        )
        role, is_super, bypass_rls = cur.fetchone()
    dbapi_connection.rollback()
    if role != API_ROLE or is_super or bypass_rls:
        dbapi_connection.close()
        raise ForbiddenDatabaseRole(
            f"L'API doit se connecter avec {API_ROLE} (reçu : {role}, "
            f"superuser={is_super}, bypassrls={bypass_rls})."
        )


def make_engine(raw_url: str, *, extra_connect_options: str = "", **kwargs) -> Engine:
    url = to_sqlalchemy_url(raw_url)
    options = "-c statement_timeout=30000"
    if extra_connect_options:
        options += " " + extra_connect_options
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=kwargs.pop("pool_size", 5),
        max_overflow=kwargs.pop("max_overflow", 5),
        connect_args={"options": options, "connect_timeout": 5},
        hide_parameters=True,
        **kwargs,
    )
    event.listen(engine, "connect", _guard_role)
    return engine


@lru_cache(maxsize=1)
def get_engine() -> Engine:
    if settings.database_url is None:
        raise RuntimeError("DATABASE_URL n'est pas configurée.")
    return make_engine(settings.database_url.get_secret_value())


def make_sessionmaker(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False, autoflush=False)


@contextmanager
def user_session(user_id: UUID, engine: Engine | None = None) -> Iterator[Session]:
    """Transaction liée à un utilisateur : commit en sortie normale, rollback sinon."""
    if not isinstance(user_id, UUID):
        raise TypeError("user_id doit être un uuid.UUID")
    factory = make_sessionmaker(engine or get_engine())
    with factory() as session, session.begin():
        session.execute(
            text("select set_config('app.user_id', :uid, true)"),
            {"uid": str(user_id)},
        )
        yield session

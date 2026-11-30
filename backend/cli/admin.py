"""Administration des utilisateurs (ARCHITECTURE.md §10).

    cd /opt/cyber-ai/backend
    ../.venv/bin/python -m cli.admin create-user --email moi@example.org --name "Moi"
    ../.venv/bin/python -m cli.admin list-users
    ../.venv/bin/python -m cli.admin set-active --email moi@example.org --inactive

Utilise MIGRATION_DATABASE_URL (personal_ai_migrator) : l'API n'a pas le droit
de créer des utilisateurs. Chaque modification est tracée dans app.audit_log.
"""
import argparse
import json
import re
import sys
from collections.abc import Sequence

from sqlalchemy import Engine, create_engine, text

from core.config import MIGRATOR_ROLE, settings
from database.urls import to_sqlalchemy_url

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class AdminError(Exception):
    pass


def admin_engine(raw_url: str | None = None) -> Engine:
    if raw_url is None:
        if settings.migration_database_url is None:
            raise AdminError("MIGRATION_DATABASE_URL n'est pas configurée.")
        raw_url = settings.migration_database_url.get_secret_value()
    url = to_sqlalchemy_url(raw_url)
    if url.username != MIGRATOR_ROLE:
        raise AdminError(f"L'administration utilise le rôle {MIGRATOR_ROLE}.")
    return create_engine(url, hide_parameters=True, pool_size=1, max_overflow=0)


def _audit(conn, user_id, action: str, details: dict) -> None:
    conn.execute(
        text(
            "insert into app.audit_log (user_id, action, target_type, target_id, details) "
            "values (:u, :a, 'user', :u, cast(:d as jsonb))"
        ),
        {"u": user_id, "a": action, "d": json.dumps({"actor": "cli.admin", **details})},
    )


def create_user(engine: Engine, email: str, name: str):
    email = email.strip()
    name = name.strip()
    if not EMAIL_RE.match(email):
        raise AdminError("Adresse e-mail invalide.")
    if not 1 <= len(name) <= 200:
        raise AdminError("Le nom doit faire entre 1 et 200 caractères.")
    with engine.begin() as conn:
        exists = conn.execute(text("select 1 from app.users where email = :e"), {"e": email}).first()
        if exists:
            raise AdminError("Un utilisateur avec cette adresse existe déjà.")
        uid = conn.execute(
            text("insert into app.users (email, display_name) values (:e, :n) returning id"),
            {"e": email, "n": name},
        ).scalar_one()
        _audit(conn, uid, "admin.user.create", {})
    return uid


def list_users(engine: Engine) -> list[tuple]:
    with engine.connect() as conn:
        return conn.execute(
            text("select id, email, display_name, is_active, created_at from app.users order by created_at")
        ).all()


def set_active(engine: Engine, email: str, active: bool) -> None:
    with engine.begin() as conn:
        uid = conn.execute(
            text("update app.users set is_active = :a where email = :e returning id"),
            {"a": active, "e": email.strip()},
        ).scalar_one_or_none()
        if uid is None:
            raise AdminError("Utilisateur introuvable.")
        _audit(conn, uid, "admin.user.activate" if active else "admin.user.deactivate", {})


def main(argv: Sequence[str] | None = None, engine: Engine | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cli.admin", description="Administration Personal AI Core")
    sub = parser.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create-user")
    c.add_argument("--email", required=True)
    c.add_argument("--name", required=True)
    sub.add_parser("list-users")
    sub.add_parser("web-token", help="Afficher le mot de passe de l'interface web")
    s = sub.add_parser("set-active")
    s.add_argument("--email", required=True)
    g = s.add_mutually_exclusive_group(required=True)
    g.add_argument("--active", dest="active", action="store_true")
    g.add_argument("--inactive", dest="active", action="store_false")
    args = parser.parse_args(argv)

    try:
        engine = engine or admin_engine()
        if args.cmd == "create-user":
            print(f"Utilisateur créé : {create_user(engine, args.email, args.name)}")
        elif args.cmd == "list-users":
            for uid, email, name, active, created in list_users(engine):
                print(f"{uid}  {'actif  ' if active else 'inactif'}  {email}  {name}  {created:%Y-%m-%d}")
        elif args.cmd == "web-token":
            from api.web import web_password
            print(f"Mot de passe web : {web_password()}")
            return 0
        elif args.cmd == "set-active":
            set_active(engine, args.email, args.active)
            print("Statut mis à jour.")
    except AdminError as exc:
        print(f"Erreur : {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

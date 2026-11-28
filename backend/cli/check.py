"""Contrôle de santé de bout en bout (ARCHITECTURE.md §14).

    cd /opt/cyber-ai/backend
    ../.venv/bin/python -m cli.check                       # infrastructure
    ../.venv/bin/python -m cli.check --email moi@example.org   # + recherche dans ses documents

Lecture seule, sauf la recherche (--email) qui est journalisée dans app.tool_calls
comme tout appel d'outil. N'affiche jamais de secret ni d'URL de connexion.
Code de sortie : 0 si tout est vert, 1 sinon.
"""
import argparse
import sys
import time
from collections.abc import Callable

import httpx
from sqlalchemy import text

OK, KO = "✅", "❌"
results: list[bool] = []


def check(label: str, fn: Callable[[], str | None]) -> None:
    t = time.perf_counter()
    try:
        detail = fn() or ""
        ok = True
    except Exception as exc:  # le message ne contient ni URL ni secret (SecretStr, describe)
        detail = f"{type(exc).__name__}: {str(exc).splitlines()[0][:160] if str(exc) else ''}"
        ok = False
    results.append(ok)
    print(f"{OK if ok else KO} {label:<48} {detail}  ({(time.perf_counter() - t) * 1000:.0f} ms)")


def section(title: str) -> None:
    print(f"\n── {title}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="cli.check")
    parser.add_argument("--email", help="vérifier aussi la recherche dans les documents de ce compte")
    args = parser.parse_args(argv)

    from core.config import API_ROLE, MIGRATOR_ROLE, embedder_token, settings

    section("Configuration")

    def cfg():
        missing = [n for n in ("app_secret_key", "database_url", "migration_database_url", "data_encryption_key")
                   if getattr(settings, n) is None]
        if missing:
            raise RuntimeError("manquant : " + ", ".join(missing))
        return "APP_SECRET_KEY, DATABASE_URL, MIGRATION_DATABASE_URL, DATA_ENCRYPTION_KEY présents"
    check("Variables de .env", cfg)

    def crypto():
        from core.crypto import cipher_from_settings
        c = cipher_from_settings()
        v = c.encrypt("test", b"check")
        assert c.decrypt(v, b"check") == b"test"
        return f"AES-256-GCM, clé v{settings.data_encryption_key_version}"
    check("Chiffrement des secrets", crypto)

    section("Base de données")
    from database.session import get_engine
    api = get_engine()

    def api_role():
        with api.connect() as c:
            role, sup, bypass = c.execute(text(
                "select current_user, rolsuper, rolbypassrls from pg_roles where rolname = current_user")).one()
        assert role == API_ROLE and not sup and not bypass
        return f"{role}, ni superuser ni bypassrls"
    check("Connexion de l'API", api_role)

    def api_privs():
        with api.connect() as c:
            bad = c.execute(text(
                "select string_agg(n, ', ') from (values ('app'), ('public'), ('extensions')) s(n) "
                "where has_schema_privilege(n, 'CREATE')")).scalar_one()
            owned = c.execute(text("select count(*) from pg_class where relowner = current_user::regrole")).scalar_one()
        if bad or owned:
            raise RuntimeError(f"CREATE sur : {bad or '-'} ; objets possédés : {owned}")
        return "aucun CREATE, aucun objet possédé"
    check("L'API ne peut pas modifier le schéma", api_privs)

    def migrations():
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        from cli.admin import admin_engine
        head = ScriptDirectory.from_config(Config("/opt/cyber-ai/backend/alembic.ini")).get_current_head()
        eng = admin_engine()
        try:
            with eng.connect() as c:
                role = c.execute(text("select current_user")).scalar_one()
                current = c.execute(text("select version_num from public.alembic_version")).scalar_one()
        finally:
            eng.dispose()
        assert role == MIGRATOR_ROLE
        if current != head:
            raise RuntimeError(f"base à {current}, code à {head}")
        return f"{current} (head)"
    check("Migrations à jour", migrations)

    def rls():
        with api.connect() as c:
            rows = c.execute(text(
                "select relname, relrowsecurity and relforcerowsecurity from pg_class "
                "where relnamespace = 'app'::regnamespace and relkind = 'r'")).all()
        weak = [n for n, ok in rows if not ok]
        if weak:
            raise RuntimeError("RLS non forcée : " + ", ".join(weak))
        return f"{len(rows)} tables, RLS activée et forcée partout"
    check("Isolation par utilisateur (RLS)", rls)

    def no_context():
        with api.connect() as c:
            n = sum(c.execute(text(f"select count(*) from app.{t}")).scalar_one()
                    for t in ("users", "documents", "document_chunks", "messages", "secrets"))
        assert n == 0, f"{n} lignes visibles sans utilisateur courant"
        return "sans utilisateur courant, 0 ligne visible"
    check("Aucune donnée visible sans identité", no_context)

    def vector():
        with api.connect() as c:
            v = c.execute(text("select extversion from pg_extension where extname = 'vector'")).scalar_one()
        return f"pgvector {v}"
    check("Extension pgvector", vector)

    section("Services")

    def api_http():
        r = httpx.get(f"http://{settings.api_host}:{settings.api_port}/health/ready", timeout=3)
        body = r.json()
        assert r.status_code == 200 and body.get("database") == "up", body
        down = [k for k in ("embedder", "llm") if body.get(k) != "up"]
        if down:
            raise RuntimeError("vus indisponibles par l'API : " + ", ".join(down))
        return f"127.0.0.1:{settings.api_port} → {body}"
    check("API (personal-ai-core)", api_http)

    def emb_health():
        body = httpx.get(f"{settings.embedder_url}/health", timeout=3).json()
        assert body.get("status") == "ready", body
        if body.get("model") != settings.embedding_model_name:
            raise RuntimeError(f"modèle {body.get('model')}, attendu {settings.embedding_model_name}")
        return body["model"]
    check("Worker d'embeddings (personal-ai-embedder)", emb_health)

    def emb_auth():
        r = httpx.post(f"{settings.embedder_url}/embed", json={"texts": ["x"]}, timeout=5)
        assert r.status_code == 401, f"HTTP {r.status_code} sans jeton"
        return "appel sans jeton refusé (401)"
    check("Worker protégé par jeton", emb_auth)

    def semantic():
        from rag.embeddings import HttpEmbedder
        e = HttpEmbedder(settings.embedder_url, settings.embedding_model_name, embedder_token())
        q, a, b = e.embed(["quand faut-il couper les roses ?",
                           "Tailler les rosiers du jardin en mars.",
                           "Déclarer ses impôts avant fin mai."])
        sa, sb = (sum(x * y for x, y in zip(q, v)) for v in (a, b))
        if sa <= sb:
            raise RuntimeError(f"rosiers {sa:.3f} ≤ impôts {sb:.3f}")
        return f"« roses » → rosiers {sa:.2f} > impôts {sb:.2f}, {len(q)} dimensions"
    check("Compréhension sémantique (bge-m3)", semantic)

    def llm_health():
        r = httpx.get(f"{settings.llm_url}/health", timeout=3)
        assert r.status_code == 200 and r.json().get("status") == "ok", f"HTTP {r.status_code}"
        return f"127.0.0.1:{settings.llm_url.rsplit(':', 1)[-1]} → {settings.llm_model_name}"
    check("Modèle de langage (personal-ai-llm)", llm_health)

    def llm_auth():
        r = httpx.post(f"{settings.llm_url}/v1/chat/completions", timeout=5,
                       json={"messages": [{"role": "user", "content": "x"}], "max_tokens": 1})
        assert r.status_code == 401, f"HTTP {r.status_code} sans clé"
        return "appel sans clé refusé (401)"
    check("Modèle protégé par clé", llm_auth)

    def llm_generate():
        from orchestrator.llm import get_llm
        c = get_llm().chat([{"role": "user", "content": "Réponds uniquement par le mot : BONJOUR"}],
                           max_tokens=8, temperature=0)
        if "BONJOUR" not in c.text.upper():
            raise RuntimeError(f"réponse inattendue : {c.text[:40]!r}")
        speed = c.timings.get("predicted_per_second")
        return f"répond « {c.text[:20]} »" + (f", {speed:.1f} tokens/s" if speed else "")
    check("Le modèle génère du texte", llm_generate)

    if args.email:
        section(f"Documents de {args.email}")
        from cli.admin import admin_engine
        from cli.ingest import resolve_user
        from database.session import user_session
        from orchestrator.tools import execute_tool

        state = {}

        def user():
            eng = admin_engine()
            try:
                state["uid"] = resolve_user(eng, args.email)
            finally:
                eng.dispose()
            with user_session(state["uid"], api) as s:
                docs, chunks = s.execute(text(
                    "select (select count(*) from app.documents), (select count(*) from app.document_chunks)")).one()
            state["chunks"] = chunks
            return f"compte actif, {docs} document(s), {chunks} fragment(s)"
        check("Compte et documents", user)

        def search():
            if not state.get("chunks"):
                raise RuntimeError("aucun document indexé")
            r = execute_tool(api, state["uid"], "knowledge.search", {"query": "comment créer un utilisateur", "k": 1})
            assert r.status == "succeeded", r.error
            hit = r.result["hits"][0]
            return f"outil knowledge.search → « {hit['title']} » #{hit['chunk_index']} ({hit['score']:.2f})"
        check("Recherche via l'outil typé", search)

    ok = all(results)
    print(f"\n{OK if ok else KO} {sum(results)}/{len(results)} contrôles réussis")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

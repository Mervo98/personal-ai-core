"""Outils types appeles par l'orchestrateur."""
import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import Engine, text
from sqlalchemy.orm import Session

from database.session import user_session

logger = logging.getLogger("personal_ai_core.tools")


class ToolArgs(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    args_model: type[ToolArgs]
    run: Callable[[Session, UUID, Any], dict]
    needs_session: bool = True


@dataclass(frozen=True)
class ToolResult:
    tool_call_id: UUID
    status: str  # succeeded | failed | rejected
    result: dict | None
    error: str | None


REGISTRY: dict[str, Tool] = {}


def register(tool: Tool) -> Tool:
    if tool.name in REGISTRY:
        raise ValueError(f"Outil déjà enregistré : {tool.name}")
    REGISTRY[tool.name] = tool
    return tool


def tool_specs() -> list[dict]:
    return [
        {"name": t.name, "description": t.description, "parameters": t.args_model.model_json_schema()}
        for t in REGISTRY.values()
    ]


def _record(session: Session, user_id: UUID, name: str, args: dict, status: str,
            result: dict | None, error: str | None, conversation_id: UUID | None) -> UUID:
    import json

    from core.field_encryption import encrypt_field

    args_json = json.dumps(args, default=str)
    a_ct, a_nonce, a_kv = encrypt_field(args_json, user_id, "tool_calls", "arguments")

    if result is not None:
        result_json = json.dumps(result, default=str)
        r_ct, r_nonce, r_kv = encrypt_field(result_json, user_id, "tool_calls", "result")
    else:
        r_ct = r_nonce = r_kv = None

    return session.execute(
        text(
            "insert into app.tool_calls (user_id, conversation_id, tool_name, "
            "arguments_ciphertext, arguments_nonce, arguments_key_version, "
            "result_ciphertext, result_nonce, result_key_version, "
            "status, error, finished_at) "
            "values (:u, :c, :n, :a_ct, :a_nonce, :a_kv, :r_ct, :r_nonce, :r_kv, "
            "cast(:s as app.tool_call_status), :e, now()) returning id"
        ),
        {"u": user_id, "c": conversation_id, "n": name,
         "a_ct": a_ct, "a_nonce": a_nonce, "a_kv": a_kv,
         "r_ct": r_ct, "r_nonce": r_nonce, "r_kv": r_kv,
         "s": status, "e": error},
    ).scalar_one()


def _safe_name(name: str) -> str:
    import re

    return name if re.fullmatch(r"[a-z][a-z0-9_.]{1,63}", name or "") else "invalid.tool_name"


def execute_tool(engine: Engine, user_id: UUID, name: str, raw_args: Any,
                 conversation_id: UUID | None = None) -> ToolResult:
    tool = REGISTRY.get(name)
    logged_args = raw_args if isinstance(raw_args, dict) else {"_raw": str(raw_args)[:1000]}

    if tool is None:
        error = "Outil inconnu."
    else:
        try:
            args = tool.args_model.model_validate(raw_args)
            error = None
        except ValidationError as exc:
            error = "Arguments invalides : " + "; ".join(
                f"{'.'.join(map(str, e['loc'])) or '?'}: {e['msg']}" for e in exc.errors()
            )
    if error is not None:
        with user_session(user_id, engine) as s:
            cid = _record(s, user_id, _safe_name(name), logged_args, "rejected", None, error, conversation_id)
        return ToolResult(cid, "rejected", None, error)

    dumped_args = args.model_dump(mode="json")
    try:
        if tool.needs_session:
            with user_session(user_id, engine) as s:
                result = tool.run(s, user_id, args)
                cid = _record(s, user_id, name, dumped_args, "succeeded", result, None, conversation_id)
        else:
            result = tool.run(None, user_id, args)
            with user_session(user_id, engine) as s:
                cid = _record(s, user_id, name, dumped_args, "succeeded", result, None, conversation_id)
        return ToolResult(cid, "succeeded", result, None)
    except Exception:
        logger.exception("outil %s en échec", name)
        error = "Échec de l'outil."
        with user_session(user_id, engine) as s:
            cid = _record(s, user_id, name, dumped_args, "failed", None, error, conversation_id)
        return ToolResult(cid, "failed", None, error)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------
VALID_DOMAINS = ("general", "cybersecurity", "finance", "programming", "entrepreneurship")


class KnowledgeSearchArgs(ToolArgs):
    query: str = Field(min_length=1, max_length=2000, description="Question ou mots-clés")
    k: int = Field(default=5, ge=1, le=20, description="Nombre de fragments à renvoyer")
    domain: str | None = Field(default=None, description="Filtrer par domaine (cybersecurity, finance, programming, entrepreneurship)")


def _knowledge_search(session: Session, user_id: UUID, args: KnowledgeSearchArgs) -> dict:
    from rag.embeddings import get_embedder
    from rag.store import search

    domain = args.domain
    if domain and domain not in VALID_DOMAINS:
        return {"error": f"Domaine inconnu : {domain}. Valeurs possibles : {', '.join(VALID_DOMAINS)}"}
    hits = search(session, args.query, get_embedder(), args.k, domain=domain, user_id=user_id)
    return {
        "hits": [
            {"document_id": str(h.document_id), "title": h.document_title,
             "chunk_index": h.chunk_index, "score": round(h.score, 4), "content": h.content}
            for h in hits
        ]
    }


register(Tool(
    name="knowledge.search",
    description="Recherche sémantique dans les documents de l'utilisateur.",
    args_model=KnowledgeSearchArgs,
    run=_knowledge_search,
))


class KnowledgeImportURLArgs(ToolArgs):
    url: str = Field(min_length=10, max_length=2000, description="URL de la page à importer")
    title: str | None = Field(default=None, max_length=500, description="Titre du document (sinon déduit de l'URL)")
    domain: str = Field(default="general", description="Domaine : cybersecurity, finance, programming, entrepreneurship, general")


def _knowledge_import_url(session: Session, user_id: UUID, args: KnowledgeImportURLArgs) -> dict:
    from cli.ingest import import_url, AdminError, VALID_DOMAINS
    from database.session import get_engine
    from rag.embeddings import get_embedder
    from core.config import settings

    if args.domain not in VALID_DOMAINS:
        return {"error": f"Domaine inconnu : {args.domain}"}
    try:
        doc_id, n = import_url(get_engine(), user_id, args.url, args.title, get_embedder(),
                                settings.storage_dir, domain=args.domain)
        return {"document_id": str(doc_id), "chunks": n, "domain": args.domain}
    except AdminError as exc:
        return {"error": str(exc)}


register(Tool(
    name="knowledge.import_url",
    description="Importe une page web ou un PDF depuis une URL dans les documents de l'utilisateur.",
    args_model=KnowledgeImportURLArgs,
    run=_knowledge_import_url,
))


# ---------------------------------------------------------------------------
# Memoire
# ---------------------------------------------------------------------------
VALID_MEMORY_KINDS = ("fact", "preference", "instruction", "summary")


class MemorySaveArgs(ToolArgs):
    content: str = Field(min_length=1, max_length=10000, description="Contenu du souvenir")
    kind: str = Field(default="fact", description="Type : fact, preference, instruction, summary")
    importance: int = Field(default=3, ge=1, le=5, description="Importance de 1 (faible) à 5 (critique)")


def _memory_save(session: Session, user_id: UUID, args: MemorySaveArgs) -> dict:
    from core.field_encryption import encrypt_field

    if args.kind not in VALID_MEMORY_KINDS:
        return {"error": f"Type inconnu : {args.kind}. Valeurs : {', '.join(VALID_MEMORY_KINDS)}"}
    ct, nonce, kv = encrypt_field(args.content, user_id, "memories", "content")

    embedding_str = None
    embedding_model = None
    try:
        from rag.embeddings import get_embedder, to_pgvector
        embedder = get_embedder()
        vectors = embedder.embed([args.content])
        embedding_str = to_pgvector(vectors[0])
        embedding_model = embedder.model_name
    except Exception:
        logger.debug("Embedder indisponible, mémoire sauvée sans embedding")

    if embedding_str:
        mid = session.execute(
            text(
                "insert into app.memories (user_id, kind, "
                "content_ciphertext, content_nonce, content_key_version, importance, "
                "embedding, embedding_model) "
                "values (:u, cast(:k as app.memory_kind), :ct, :nonce, :kv, :i, "
                "cast(:emb as vector), :emb_model) returning id"
            ),
            {"u": user_id, "k": args.kind, "ct": ct, "nonce": nonce, "kv": kv,
             "i": args.importance, "emb": embedding_str, "emb_model": embedding_model},
        ).scalar_one()
    else:
        mid = session.execute(
            text(
                "insert into app.memories (user_id, kind, "
                "content_ciphertext, content_nonce, content_key_version, importance) "
                "values (:u, cast(:k as app.memory_kind), :ct, :nonce, :kv, :i) returning id"
            ),
            {"u": user_id, "k": args.kind, "ct": ct, "nonce": nonce, "kv": kv, "i": args.importance},
        ).scalar_one()
    return {"memory_id": str(mid), "saved": True}


register(Tool(
    name="memory.save",
    description="Mémorise une information importante pour l'utilisateur.",
    args_model=MemorySaveArgs,
    run=_memory_save,
))


class MemoryRecallArgs(ToolArgs):
    query: str = Field(min_length=1, max_length=2000, description="Sujet ou mots-clés")
    limit: int = Field(default=5, ge=1, le=20, description="Nombre maximum de souvenirs")


def _memory_recall(session: Session, user_id: UUID, args: MemoryRecallArgs) -> dict:
    from core.field_encryption import decrypt_field

    try:
        from rag.embeddings import get_embedder, to_pgvector
        embedder = get_embedder()
        query_vec = embedder.embed([args.query])[0]
        query_str = to_pgvector(query_vec)

        rows = session.execute(
            text(
                "select id, kind::text, content_ciphertext, content_nonce, content_key_version, "
                "importance, created_at, "
                "1 - (embedding <=> cast(:q as vector)) as score "
                "from app.memories "
                "where embedding is not null "
                "and (expires_at is null or expires_at > now()) "
                "order by embedding <=> cast(:q as vector) "
                "limit :n"
            ),
            {"q": query_str, "n": args.limit},
        ).all()

        return {
            "memories": [
                {"id": str(r[0]), "kind": r[1],
                 "content": decrypt_field(r[2], r[3], r[4], user_id, "memories", "content"),
                 "importance": r[5], "created_at": str(r[6]), "score": round(r[7], 4)}
                for r in rows
            ]
        }
    except Exception:
        logger.debug("Recall sémantique indisponible, fallback substring")

    rows = session.execute(
        text(
            "select id, kind::text, content_ciphertext, content_nonce, content_key_version, "
            "importance, created_at "
            "from app.memories "
            "where (expires_at is null or expires_at > now()) "
            "order by importance desc, updated_at desc limit 100"
        ),
    ).all()
    query_lower = args.query.lower()
    matches = []
    for r in rows:
        content = decrypt_field(r[2], r[3], r[4], user_id, "memories", "content")
        if query_lower in content.lower():
            matches.append({
                "id": str(r[0]), "kind": r[1], "content": content,
                "importance": r[5], "created_at": str(r[6]),
            })
            if len(matches) >= args.limit:
                break
    return {"memories": matches}


register(Tool(
    name="memory.recall",
    description="Retrouve des souvenirs liés à un sujet (recherche sémantique, puis plein texte si indisponible).",
    args_model=MemoryRecallArgs,
    run=_memory_recall,
))


class MemoryListArgs(ToolArgs):
    kind: str | None = Field(default=None, description="Filtrer par type")
    limit: int = Field(default=10, ge=1, le=50, description="Nombre maximum de souvenirs")


def _memory_list(session: Session, user_id: UUID, args: MemoryListArgs) -> dict:
    from core.field_encryption import decrypt_field

    if args.kind and args.kind not in VALID_MEMORY_KINDS:
        return {"error": f"Type inconnu : {args.kind}. Valeurs : {', '.join(VALID_MEMORY_KINDS)}"}
    where = "where (expires_at is null or expires_at > now())"
    params: dict = {"n": args.limit}
    if args.kind:
        where += " and kind = cast(:k as app.memory_kind)"
        params["k"] = args.kind
    rows = session.execute(
        text(
            f"select id, kind::text, content_ciphertext, content_nonce, content_key_version, "
            f"importance, created_at "
            f"from app.memories {where} "
            f"order by updated_at desc limit :n"
        ),
        params,
    ).all()
    return {
        "count": len(rows),
        "memories": [
            {"id": str(r[0]), "kind": r[1],
             "content": decrypt_field(r[2], r[3], r[4], user_id, "memories", "content"),
             "importance": r[5], "created_at": str(r[6])}
            for r in rows
        ],
    }


register(Tool(
    name="memory.list",
    description="Liste les souvenirs de l'utilisateur (exclut les expirés).",
    args_model=MemoryListArgs,
    run=_memory_list,
))


class MemoryDeleteArgs(ToolArgs):
    memory_id: str = Field(min_length=1, max_length=36, description="ID du souvenir à supprimer")


def _memory_delete(session: Session, user_id: UUID, args: MemoryDeleteArgs) -> dict:
    try:
        mid = UUID(args.memory_id)
    except ValueError:
        return {"error": "ID invalide."}

    deleted = session.execute(
        text("delete from app.memories where id = :mid returning id"),
        {"mid": mid},
    ).first()
    if deleted is None:
        return {"error": "Souvenir introuvable."}
    return {"deleted": True, "memory_id": str(mid)}


register(Tool(
    name="memory.delete",
    description="Supprime un souvenir de l'utilisateur.",
    args_model=MemoryDeleteArgs,
    run=_memory_delete,
))


# ---------------------------------------------------------------------------
# Execution shell
# ---------------------------------------------------------------------------


class ShellExecuteArgs(ToolArgs):
    command: str = Field(min_length=1, max_length=4000, description="Commande shell")
    working_dir: str = Field(default="/opt/cyber-ai", max_length=500, description="Répertoire de travail")
    timeout: int = Field(default=120, ge=1, le=300, description="Timeout en secondes")


_SHELL_ENV_EXTRA = {
    "PATH": "/opt/cyber-ai/venv_sqlmap/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
}


def _shell_execute(session: Session, user_id: UUID, args: ShellExecuteArgs) -> dict:
    import os
    import subprocess

    env = {**os.environ, **_SHELL_ENV_EXTRA}
    try:
        proc = subprocess.run(
            args.command, shell=True, capture_output=True, text=True,
            timeout=args.timeout, cwd=args.working_dir, env=env,
        )
        max_out = 10_000
        stdout = proc.stdout[:max_out] if proc.stdout else ""
        stderr = proc.stderr[:5000] if proc.stderr else ""
        return {
            "exit_code": proc.returncode,
            "stdout": stdout,
            "stderr": stderr,
            "truncated": len(proc.stdout or "") > max_out or len(proc.stderr or "") > 5000,
        }
    except subprocess.TimeoutExpired:
        return {"error": f"Commande interrompue après {args.timeout}s", "exit_code": -1}
    except OSError as exc:
        return {"error": str(exc), "exit_code": -1}


register(Tool(
    name="shell.execute",
    description="Exécute une commande shell sur le serveur et renvoie stdout/stderr.",
    args_model=ShellExecuteArgs,
    run=_shell_execute,
    needs_session=False,
))

import orchestrator.tools_web  # noqa: E402, F401 — enregistre les outils internet

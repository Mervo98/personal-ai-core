"""Outils typés appelés par l'orchestrateur (règle : le modèle n'exécute jamais de SQL).

Le modèle propose `{"tool": <nom>, "arguments": {...}}`. L'orchestrateur :
1. vérifie que l'outil existe dans le registre (liste blanche) ;
2. valide les arguments avec le modèle pydantic de l'outil (champs inconnus refusés) ;
3. exécute l'outil dans `user_session(user_id)` (rôle API, RLS) ;
4. journalise l'appel dans app.tool_calls (rejected / succeeded / failed).
Les erreurs internes ne sont jamais renvoyées telles quelles au modèle.
"""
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
    """Description des outils transmise au modèle (JSON Schema des arguments)."""
    return [
        {"name": t.name, "description": t.description, "parameters": t.args_model.model_json_schema()}
        for t in REGISTRY.values()
    ]


def _record(session: Session, user_id: UUID, name: str, args: dict, status: str,
            result: dict | None, error: str | None, conversation_id: UUID | None) -> UUID:
    import json

    return session.execute(
        text(
            "insert into app.tool_calls (user_id, conversation_id, tool_name, arguments, result, status, error, finished_at) "
            "values (:u, :c, :n, cast(:a as jsonb), cast(:r as jsonb), cast(:s as app.tool_call_status), :e, now()) "
            "returning id"
        ),
        {"u": user_id, "c": conversation_id, "n": name, "a": json.dumps(args, default=str),
         "r": None if result is None else json.dumps(result, default=str), "s": status, "e": error},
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

    try:
        with user_session(user_id, engine) as s:
            result = tool.run(s, user_id, args)
            cid = _record(s, user_id, name, args.model_dump(mode="json"), "succeeded", result, None, conversation_id)
        return ToolResult(cid, "succeeded", result, None)
    except Exception:
        logger.exception("outil %s en échec", name)
        error = "Échec de l'outil."
        with user_session(user_id, engine) as s:
            cid = _record(s, user_id, name, args.model_dump(mode="json"), "failed", None, error, conversation_id)
        return ToolResult(cid, "failed", None, error)


# ---------------------------------------------------------------------------
# Outils
# ---------------------------------------------------------------------------
class KnowledgeSearchArgs(ToolArgs):
    query: str = Field(min_length=1, max_length=2000, description="Question ou mots-clés")
    k: int = Field(default=5, ge=1, le=20, description="Nombre de fragments à renvoyer")


def _knowledge_search(session: Session, user_id: UUID, args: KnowledgeSearchArgs) -> dict:
    from rag.embeddings import get_embedder
    from rag.store import search

    hits = search(session, args.query, get_embedder(), args.k)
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

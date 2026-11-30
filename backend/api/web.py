"""Interface web : authentification, chat WebSocket, API REST conversations."""
import asyncio
import base64
import hashlib
import hmac
import json
import logging
import queue
import time
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.requests import Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel
from sqlalchemy import text

from core.config import settings
from database.session import get_engine, user_session

router = APIRouter()
logger = logging.getLogger(__name__)

_STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

# ── Authentification ──────────────────────────────────────────────

_WEB_SECRET = hmac.new(
    settings.app_secret_key.get_secret_value().encode(),
    b"personal-ai-core/web/v1",
    hashlib.sha256,
).digest()

_TOKEN_DURATION = 86400 * 7


def web_password() -> str:
    """Mot de passe d'acces a l'interface web, derive de APP_SECRET_KEY."""
    return hmac.new(
        settings.app_secret_key.get_secret_value().encode(),
        b"personal-ai-core/web/v1",
        hashlib.sha256,
    ).hexdigest()[:32]


def _sign(payload: bytes) -> str:
    return hmac.new(_WEB_SECRET, payload, hashlib.sha256).hexdigest()


def _create_token(user_id: UUID, email: str) -> str:
    data = json.dumps({
        "u": str(user_id), "e": email,
        "exp": int(time.time()) + _TOKEN_DURATION,
    }).encode()
    return base64.urlsafe_b64encode(data).decode() + "." + _sign(data)


def _verify_token(token: str) -> dict | None:
    try:
        b64, sig = token.rsplit(".", 1)
        payload = base64.urlsafe_b64decode(b64)
        if not hmac.compare_digest(sig, _sign(payload)):
            return None
        data = json.loads(payload)
        if data["exp"] < time.time():
            return None
        return {"user_id": UUID(data["u"]), "email": data["e"]}
    except Exception:
        return None


def _require_user(request: Request) -> dict:
    auth = request.headers.get("authorization", "")
    if not auth.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Non authentifie.")
    user = _verify_token(auth[7:])
    if user is None:
        raise HTTPException(status_code=401, detail="Session expiree.")
    return user


# ── Page principale ───────────────────────────────────────────────

@router.get("/chat")
async def chat_page():
    return FileResponse(_STATIC_DIR / "index.html", media_type="text/html")


# ── Auth endpoint ─────────────────────────────────────────────────

class _LoginBody(BaseModel):
    email: str
    password: str


@router.post("/api/auth/login")
async def login(body: _LoginBody):
    if not hmac.compare_digest(body.password, web_password()):
        raise HTTPException(status_code=401, detail="Mot de passe incorrect.")
    from cli.admin import admin_engine
    from cli.ingest import resolve_user
    engine = admin_engine()
    try:
        user_id = resolve_user(engine, body.email)
    except Exception:
        raise HTTPException(status_code=401, detail="Utilisateur introuvable ou inactif.")
    finally:
        engine.dispose()
    return {"token": _create_token(user_id, body.email)}


# ── REST : conversations ──────────────────────────────────────────

@router.get("/api/conversations")
async def list_conversations(user: dict = Depends(_require_user)):
    engine = get_engine()
    with user_session(user["user_id"], engine) as s:
        rows = s.execute(text(
            "select c.id, c.title, c.updated_at, count(m.id) as msg_count "
            "from app.conversations c "
            "left join app.messages m on m.conversation_id = c.id "
            "group by c.id order by c.updated_at desc limit 50"
        )).all()
    return [
        {
            "id": str(r.id), "title": r.title,
            "updated_at": r.updated_at.isoformat(),
            "message_count": r.msg_count,
        }
        for r in rows
    ]


@router.get("/api/conversations/{conversation_id}/messages")
async def get_messages(conversation_id: UUID, user: dict = Depends(_require_user)):
    from core.field_encryption import decrypt_field
    engine = get_engine()
    uid = user["user_id"]
    with user_session(uid, engine) as s:
        if s.execute(text(
            "select 1 from app.conversations where id = :c"
        ), {"c": conversation_id}).first() is None:
            raise HTTPException(status_code=404, detail="Conversation introuvable.")
        rows = s.execute(text(
            "select id, role, content_ciphertext, content_nonce, content_key_version, "
            "metadata, created_at from app.messages where conversation_id = :c "
            "order by created_at"
        ), {"c": conversation_id}).all()
    messages = []
    for r in rows:
        content = decrypt_field(
            r.content_ciphertext, r.content_nonce, r.content_key_version,
            uid, "messages", "content",
        )
        meta = r.metadata or {}
        messages.append({
            "id": str(r.id), "role": r.role, "content": content,
            "sources": meta.get("sources", []),
            "tool_calls": meta.get("tool_calls", []),
            "created_at": r.created_at.isoformat(),
        })
    return messages


@router.delete("/api/conversations/{conversation_id}")
async def delete_conversation(conversation_id: UUID, user: dict = Depends(_require_user)):
    engine = get_engine()
    with user_session(user["user_id"], engine) as s:
        exists = s.execute(
            text("select 1 from app.conversations where id = :c"),
            {"c": conversation_id},
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail="Conversation introuvable.")
        s.execute(
            text("delete from app.messages where conversation_id = :c"),
            {"c": conversation_id},
        )
        s.execute(
            text("delete from app.conversations where id = :c"),
            {"c": conversation_id},
        )
    return {"deleted": True}


# ── REST : documents ─────────────────────────────────────────────

@router.get("/api/documents")
async def list_documents(user: dict = Depends(_require_user)):
    engine = get_engine()
    uid = user["user_id"]
    with user_session(uid, engine) as s:
        rows = s.execute(text(
            "select d.id, d.title, d.source_uri, d.mime_type, d.size_bytes, d.domain::text, "
            "d.created_at, count(c.id) as chunk_count "
            "from app.documents d "
            "left join app.document_chunks c on c.document_id = d.id "
            "group by d.id order by d.created_at desc limit 200"
        )).all()
    return [
        {
            "id": str(r[0]), "title": r[1], "source_uri": r[2],
            "mime_type": r[3], "size_bytes": r[4], "domain": r[5],
            "created_at": r[6].isoformat(), "chunk_count": r[7],
        }
        for r in rows
    ]


@router.post("/api/documents/upload")
async def upload_document(
    file: UploadFile,
    user: dict = Depends(_require_user),
    title: str | None = None,
    domain: str = "general",
):
    from cli.ingest import add_document, AdminError, ALLOWED, MAX_BYTES

    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in ALLOWED:
        raise HTTPException(status_code=400, detail=f"Type non pris en charge. Acceptes : {', '.join(ALLOWED)}")

    raw = await file.read()
    if len(raw) > MAX_BYTES:
        raise HTTPException(status_code=400, detail="Fichier trop volumineux (10 Mo max).")

    import tempfile
    tmp = Path(tempfile.mktemp(suffix=suffix))
    try:
        tmp.write_bytes(raw)
        from rag.embeddings import get_embedder
        doc_id, n = add_document(
            get_engine(), user["user_id"], tmp,
            title or file.filename or "Sans titre",
            get_embedder(), settings.storage_dir, domain,
        )
    except AdminError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        logger.exception("Erreur upload document")
        raise HTTPException(status_code=500, detail="Erreur lors de l'ingestion.")
    finally:
        tmp.unlink(missing_ok=True)

    return {"document_id": str(doc_id), "chunks": n}


@router.get("/api/documents/{document_id}/download")
async def download_document(document_id: UUID, request: Request, token: str = Query(None)):
    auth = request.headers.get("authorization", "")
    raw_token = auth[7:] if auth.startswith("Bearer ") else token
    if not raw_token:
        raise HTTPException(status_code=401, detail="Non authentifie.")
    user = _verify_token(raw_token)
    if user is None:
        raise HTTPException(status_code=401, detail="Session expiree.")
    engine = get_engine()
    uid = user["user_id"]
    with user_session(uid, engine) as s:
        row = s.execute(text(
            "select title, mime_type, storage_path from app.documents where id = :d"
        ), {"d": document_id}).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Document introuvable.")
    fpath = Path(settings.storage_dir) / row[2]
    if not fpath.is_file():
        raise HTTPException(status_code=404, detail="Fichier absent du stockage.")
    return FileResponse(fpath, media_type=row[1] or "application/octet-stream",
                        filename=row[0] + Path(row[2]).suffix)


@router.delete("/api/documents/{document_id}")
async def delete_document(document_id: UUID, user: dict = Depends(_require_user)):
    from cli.ingest import remove_document, AdminError
    try:
        remove_document(get_engine(), user["user_id"], document_id, settings.storage_dir)
    except AdminError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return {"deleted": True}


# ── REST : mémoires ──────────────────────────────────────────────

@router.get("/api/memories")
async def list_memories(user: dict = Depends(_require_user)):
    from core.field_encryption import decrypt_field
    engine = get_engine()
    uid = user["user_id"]
    with user_session(uid, engine) as s:
        rows = s.execute(text(
            "select id, kind::text, content_ciphertext, content_nonce, content_key_version, "
            "importance, created_at "
            "from app.memories "
            "where (expires_at is null or expires_at > now()) "
            "order by importance desc, updated_at desc limit 100"
        )).all()
    return [
        {
            "id": str(r[0]), "kind": r[1],
            "content": decrypt_field(r[2], r[3], r[4], uid, "memories", "content"),
            "importance": r[5], "created_at": r[6].isoformat(),
        }
        for r in rows
    ]


@router.delete("/api/memories/{memory_id}")
async def delete_memory(memory_id: UUID, user: dict = Depends(_require_user)):
    engine = get_engine()
    with user_session(user["user_id"], engine) as s:
        deleted = s.execute(
            text("delete from app.memories where id = :mid returning id"),
            {"mid": memory_id},
        ).first()
    if deleted is None:
        raise HTTPException(status_code=404, detail="Souvenir introuvable.")
    return {"deleted": True}


# ── REST : feedback (auto-apprentissage) ─────────────────────────

class _FeedbackBody(BaseModel):
    rating: int
    comment: str | None = None


@router.post("/api/messages/{message_id}/feedback")
async def submit_feedback(message_id: UUID, body: _FeedbackBody, user: dict = Depends(_require_user)):
    if body.rating not in (-1, 1):
        raise HTTPException(status_code=400, detail="rating doit être -1 ou 1.")
    engine = get_engine()
    uid = user["user_id"]
    with user_session(uid, engine) as s:
        msg = s.execute(text("select 1 from app.messages where id = :m"), {"m": message_id}).first()
        if msg is None:
            raise HTTPException(status_code=404, detail="Message introuvable.")
        s.execute(
            text(
                "insert into app.feedback (user_id, message_id, rating, comment) "
                "values (:u, :m, :r, :c) "
                "on conflict (user_id, message_id) do update set rating = :r, comment = :c"
            ),
            {"u": uid, "m": message_id, "r": body.rating, "c": body.comment},
        )
    return {"saved": True}


@router.get("/api/feedback/export")
async def export_feedback(user: dict = Depends(_require_user)):
    """Exporte les paires (question, réponse) bien notées au format fine-tuning."""
    from core.field_encryption import decrypt_field
    engine = get_engine()
    uid = user["user_id"]
    with user_session(uid, engine) as s:
        rows = s.execute(text(
            "select m_user.content_ciphertext  as q_ct, "
            "       m_user.content_nonce       as q_nonce, "
            "       m_user.content_key_version  as q_kv, "
            "       m_ai.content_ciphertext     as a_ct, "
            "       m_ai.content_nonce          as a_nonce, "
            "       m_ai.content_key_version    as a_kv "
            "from app.feedback f "
            "join app.messages m_ai   on m_ai.id = f.message_id "
            "join app.messages m_user on m_user.conversation_id = m_ai.conversation_id "
            "     and m_user.role = 'user' "
            "     and m_user.created_at = ( "
            "         select max(mu.created_at) from app.messages mu "
            "         where mu.conversation_id = m_ai.conversation_id "
            "           and mu.role = 'user' and mu.created_at < m_ai.created_at "
            "     ) "
            "where f.rating = 1 "
            "order by f.created_at"
        )).all()
    pairs = []
    for r in rows:
        try:
            q = decrypt_field(r[0], r[1], r[2], uid, "messages", "content")
            a = decrypt_field(r[3], r[4], r[5], uid, "messages", "content")
            pairs.append({"instruction": q, "output": a})
        except Exception:
            continue
    return {"count": len(pairs), "pairs": pairs}


# ── WebSocket : chat streaming ────────────────────────────────────

@router.websocket("/ws/chat")
async def ws_chat(ws: WebSocket, token: str = Query(...)):
    user = _verify_token(token)
    if user is None:
        await ws.close(code=4001, reason="Non authentifie.")
        return
    await ws.accept()
    engine = get_engine()
    uid = user["user_id"]

    try:
        while True:
            raw = await ws.receive_json()
            if raw.get("type") != "chat" or not raw.get("message", "").strip():
                await ws.send_json({"type": "error", "message": "Message invalide."})
                continue

            question = raw["message"].strip()
            conv_id = UUID(raw["conversation_id"]) if raw.get("conversation_id") else None
            q: queue.Queue = queue.Queue()

            def on_token(tok: str) -> None:
                q.put(("token", tok))

            def on_tool(name: str, args: dict) -> None:
                q.put(("tool", name, args))

            from orchestrator.chat import answer

            loop = asyncio.get_running_loop()
            future = loop.run_in_executor(
                None,
                lambda q=question, c=conv_id: answer(
                    engine, uid, q, c, on_token=on_token, on_tool=on_tool,
                ),
            )

            while not future.done():
                try:
                    item = q.get_nowait()
                    if item[0] == "token":
                        await ws.send_json({"type": "token", "text": item[1]})
                    else:
                        await ws.send_json({"type": "tool", "name": item[1],
                                            "arguments": item[2]})
                except queue.Empty:
                    await asyncio.sleep(0.05)

            while not q.empty():
                item = q.get_nowait()
                if item[0] == "token":
                    await ws.send_json({"type": "token", "text": item[1]})
                else:
                    await ws.send_json({"type": "tool", "name": item[1],
                                        "arguments": item[2]})

            try:
                result = future.result()
                await ws.send_json({
                    "type": "done",
                    "conversation_id": str(result.conversation_id),
                    "message_id": str(result.message_id),
                    "sources": [
                        {"number": s.number, "title": s.title,
                         "score": round(s.score, 3)}
                        for s in result.sources
                    ],
                    "timings": result.timings,
                    "model": result.model,
                })
            except Exception as exc:
                await ws.send_json({"type": "error", "message": str(exc)[:500]})

    except WebSocketDisconnect:
        pass
    except Exception:
        try:
            await ws.close(code=1011)
        except Exception:
            pass

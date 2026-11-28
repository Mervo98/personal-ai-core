import logging

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text

from database.session import get_engine

logger = logging.getLogger("personal_ai_core")

app = FastAPI(
    title="Personal AI Core",
    description="Private General-Purpose AI Platform",
    version="0.1.0",
    docs_url=None,
    redoc_url=None,
    openapi_url=None,
)


@app.get("/")
async def root():
    return {
        "name": "Personal AI Core",
        "version": "0.1.0",
        "status": "operational",
    }


@app.get("/health")
async def health():
    """Vivacité : le processus répond (aucune dépendance)."""
    return {
        "status": "healthy",
        "service": "personal-ai-core",
    }


@app.get("/health/ready")
def ready():
    """Disponibilité : la base répond avec le rôle de l'API. Aucun détail d'erreur exposé."""
    try:
        with get_engine().connect() as conn:
            conn.execute(text("select 1"))
    except Exception:
        logger.exception("readiness: base de données indisponible")
        return JSONResponse(status_code=503, content={"status": "unavailable", "database": "down"})
    return {"status": "ready", "database": "up"}

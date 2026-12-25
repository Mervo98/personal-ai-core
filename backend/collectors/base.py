"""Socle commun des connecteurs de collecte : telechargement, provenance, dedup.

Arborescence (hors git, voir .gitignore) :
    data/collect/raw/<source>/...      originaux conserves (verifies par sha256)
    data/collect/docs/<source>/*.md    documents normalises prets a indexer
    data/collect/manifest.json         etat de chaque source (date, version, sha, volume)
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import httpx

logger = logging.getLogger("personal_ai_core.collectors")

# Racine des donnees collectees : /opt/cyber-ai/data/collect
DATA_ROOT = Path(__file__).resolve().parents[2] / "data" / "collect"
RAW_DIR = DATA_ROOT / "raw"
DOCS_DIR = DATA_ROOT / "docs"
MANIFEST_PATH = DATA_ROOT / "manifest.json"

_HEADERS = {"User-Agent": "CyberAI-KnowledgeCollector/1.0 (personal, non-commercial)"}


@dataclass(frozen=True)
class Source:
    """Metadonnees d'une source : identite, licence, provenance."""
    key: str
    name: str
    license: str
    homepage: str
    domain: str = "cybersecurity"
    description: str = ""


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def today() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")


def slugify(value: str, maxlen: int = 80) -> str:
    value = re.sub(r"[^\w\s.-]", "", value.strip().lower())
    value = re.sub(r"[\s_]+", "-", value).strip("-")
    return (value or "doc")[:maxlen]


def sha256_bytes(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def download(url: str, dest: Path, *, timeout: float = 120.0, retries: int = 4,
             headers: dict | None = None) -> Path:
    """Telecharge url vers dest (streaming, reprise simple par re-telechargement).

    Reessaie les erreurs reseau avec backoff. Conserve l'original tel quel.
    """
    dest.parent.mkdir(parents=True, exist_ok=True)
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            tmp = dest.with_suffix(dest.suffix + ".part")
            with httpx.stream("GET", url, timeout=timeout, follow_redirects=True,
                              headers={**_HEADERS, **(headers or {})}) as r:
                r.raise_for_status()
                with open(tmp, "wb") as fh:
                    for chunk in r.iter_bytes(chunk_size=65536):
                        fh.write(chunk)
            tmp.replace(dest)
            logger.info("downloaded %s -> %s (%d bytes)", url, dest.name, dest.stat().st_size)
            return dest
        except httpx.HTTPStatusError as exc:
            # Les erreurs client (sauf 429) ne se resolvent pas en reessayant.
            if exc.response.status_code != 429 and 400 <= exc.response.status_code < 500:
                raise RuntimeError(f"Echec telechargement {url} : HTTP {exc.response.status_code}") from exc
            last_exc = exc
            time.sleep(2 ** attempt)
        except (httpx.HTTPError, OSError) as exc:
            last_exc = exc
            wait = 2 ** attempt
            logger.warning("download failed (%s), retry in %ds: %s", attempt + 1, wait, str(exc)[:200])
            time.sleep(wait)
    raise RuntimeError(f"Echec telechargement {url} : {last_exc}")


def fetch_json(url: str, *, timeout: float = 60.0, retries: int = 4,
               headers: dict | None = None, params: dict | None = None) -> dict | list:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            r = httpx.get(url, timeout=timeout, follow_redirects=True,
                          headers={**_HEADERS, **(headers or {})}, params=params)
            r.raise_for_status()
            return r.json()
        except (httpx.HTTPError, ValueError) as exc:
            last_exc = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Echec JSON {url} : {last_exc}")


def raw_dir(source: Source) -> Path:
    d = RAW_DIR / source.key
    d.mkdir(parents=True, exist_ok=True)
    return d


def docs_dir(source: Source) -> Path:
    d = DOCS_DIR / source.key
    d.mkdir(parents=True, exist_ok=True)
    return d


def write_doc(source: Source, slug: str, title: str, body: str, *,
              url: str = "", version: str = "", extra_meta: dict | None = None) -> Path | None:
    """Ecrit un document markdown normalise avec en-tete de provenance.

    Deduplique par sha256 du corps : si le meme contenu existe deja pour ce slug,
    ne reecrit pas. Ecrit aussi un sidecar .meta.json (source, licence, date, sha).
    Retourne le chemin si ecrit/mis a jour, None si inchange (deja present).
    """
    body = body.strip()
    if not body:
        return None
    digest = sha256_bytes(body.encode("utf-8"))
    dest = docs_dir(source) / f"{slugify(slug)}.md"
    meta_path = dest.with_suffix(".meta.json")

    if meta_path.exists():
        try:
            prev = json.loads(meta_path.read_text(encoding="utf-8"))
            if prev.get("sha256") == digest:
                return None  # inchange
        except (ValueError, OSError):
            pass

    header = (
        f"# {title}\n\n"
        f"> Source : {source.name}\n"
        f"> Licence : {source.license}\n"
        f"> Reference : {url or source.homepage}\n"
        f"> Version : {version or 'n/a'}\n"
        f"> Collecte le : {today()}\n\n"
        "---\n\n"
    )
    dest.write_text(header + body + "\n", encoding="utf-8")
    meta = {
        "source": source.key, "source_name": source.name, "license": source.license,
        "url": url or source.homepage, "version": version, "title": title,
        "domain": source.domain, "sha256": digest, "collected_at": now_iso(),
        "bytes": len((header + body).encode("utf-8")),
    }
    if extra_meta:
        meta.update(extra_meta)
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return dest


# --- Manifest : etat global de la collecte -------------------------------------

def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        try:
            return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            return {}
    return {}


def save_manifest(manifest: dict) -> None:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")


def record_source(source: Source, *, docs: int, version: str = "", notes: str = "") -> None:
    manifest = load_manifest()
    d = docs_dir(source)
    files = list(d.glob("*.md"))
    manifest[source.key] = {
        "name": source.name, "license": source.license, "homepage": source.homepage,
        "domain": source.domain, "version": version, "docs": docs,
        "docs_on_disk": len(files),
        "bytes_on_disk": sum(f.stat().st_size for f in files),
        "last_run": now_iso(), "notes": notes,
    }
    save_manifest(manifest)

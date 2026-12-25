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
    """Metadonnees d'une source : identite, licence, provenance, categorie.

    category : offensive | defensive | detection | response | threat_intel | reference
    (separe les connaissances offensives autorisees, defensives, de detection
    et de reponse a incident, comme demande).
    """
    key: str
    name: str
    license: str
    homepage: str
    domain: str = "cybersecurity"
    category: str = "reference"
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
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 429 and 400 <= exc.response.status_code < 500:
                raise RuntimeError(f"Echec JSON {url} : HTTP {exc.response.status_code}") from exc
            last_exc = exc
            time.sleep(2 ** attempt)
        except (httpx.HTTPError, ValueError) as exc:
            last_exc = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Echec JSON {url} : {last_exc}")


def fetch_text(url: str, *, timeout: float = 120.0, retries: int = 4,
               headers: dict | None = None) -> str:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            r = httpx.get(url, timeout=timeout, follow_redirects=True,
                          headers={**_HEADERS, **(headers or {})})
            r.raise_for_status()
            return r.text
        except httpx.HTTPStatusError as exc:
            if exc.response.status_code != 429 and 400 <= exc.response.status_code < 500:
                raise RuntimeError(f"Echec texte {url} : HTTP {exc.response.status_code}") from exc
            last_exc = exc
            time.sleep(2 ** attempt)
        except httpx.HTTPError as exc:
            last_exc = exc
            time.sleep(2 ** attempt)
    raise RuntimeError(f"Echec texte {url} : {last_exc}")


def _safe_members(tf, dest: Path):
    """Filtre les membres d'archive dangereux (chemins absolus / traversal)."""
    dest = dest.resolve()
    for m in tf.getmembers():
        target = (dest / m.name).resolve()
        if dest == target or dest in target.parents:
            if m.isfile() or m.isdir():
                yield m


def download_tar(url: str, extract_to: Path, *, timeout: float = 300.0) -> Path:
    """Telecharge une archive tar(.gz) et l'extrait de facon sure dans extract_to."""
    import tarfile
    archive = extract_to.parent / (extract_to.name + ".tar.gz")
    download(url, archive, timeout=timeout)
    extract_to.mkdir(parents=True, exist_ok=True)
    with tarfile.open(archive) as tf:
        tf.extractall(extract_to, members=list(_safe_members(tf, extract_to)))
    return extract_to


def parse_feed(xml_text: str) -> list[dict]:
    """Parse un flux RSS ou Atom en liste d'entrees {title, link, summary, date}."""
    from xml.etree import ElementTree as ET

    def local(tag: str) -> str:
        return tag.rsplit("}", 1)[-1]

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    def text_of(el, *names):
        for child in el:
            if local(child.tag) in names:
                return " ".join("".join(child.itertext()).split())
        return ""

    def link_of(el):
        for child in el:
            if local(child.tag) == "link":
                href = child.get("href")
                if href:
                    return href
                if child.text:
                    return child.text.strip()
        return ""

    entries: list[dict] = []
    for el in root.iter():
        if local(el.tag) in ("item", "entry"):
            entries.append({
                "title": text_of(el, "title"),
                "link": link_of(el),
                "summary": text_of(el, "description", "summary", "content"),
                "date": text_of(el, "pubDate", "published", "updated"),
            })
    return entries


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
        f"> Categorie : {source.category}\n"
        f"> Licence : {source.license}\n"
        f"> Reference : {url or source.homepage}\n"
        f"> Version : {version or 'n/a'}\n"
        f"> Collecte le : {today()}\n\n"
        "---\n\n"
    )
    dest.write_text(header + body + "\n", encoding="utf-8")
    meta = {
        "source": source.key, "source_name": source.name, "license": source.license,
        "category": source.category, "url": url or source.homepage, "version": version,
        "title": title, "domain": source.domain, "sha256": digest, "collected_at": now_iso(),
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
        "domain": source.domain, "category": source.category, "version": version, "docs": docs,
        "docs_on_disk": len(files),
        "bytes_on_disk": sum(f.stat().st_size for f in files),
        "last_run": now_iso(), "notes": notes,
    }
    save_manifest(manifest)

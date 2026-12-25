"""Validation (lecture seule) de la collecte : totaux, doublons, vides, metadonnees.

Ne modifie, ne supprime et n'indexe rien. Verifie uniquement l'etat sur disque
des documents normalises sous data/collect/ et le compare au manifest.
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from pathlib import Path

from collectors import base
from collectors.catalog import SOURCES

_SEP = "\n---\n\n"
# Champs de provenance indispensables (hors category, ajoute plus tard).
_CORE_META = ("source", "license", "url", "sha256", "collected_at", "title")
_MIN_BODY_CHARS = 50      # en dessous : document considere vide
_THIN_BODY_CHARS = 200    # en dessous : document maigre (contenu pauvre, ex. redirection)


def _body(md_text: str) -> str:
    """Retourne le corps (hors en-tete de provenance)."""
    return md_text.split(_SEP, 1)[1].strip() if _SEP in md_text else md_text.strip()


def _scan_source(key: str) -> dict:
    d = base.DOCS_DIR / key
    md_files = sorted(d.glob("*.md")) if d.exists() else []
    meta_files = sorted(d.glob("*.meta.json")) if d.exists() else []

    empty = 0
    thin = 0             # corps court (contenu pauvre, ex. redirection, stub)
    core_ko = 0          # meta absent ou champ de provenance de base manquant
    no_category = 0      # meta present mais sans champ category (ancien format)
    body_lens: list[int] = []
    shas: list[str] = []

    for md in md_files:
        text = md.read_text(encoding="utf-8", errors="replace")
        blen = len(_body(text))
        body_lens.append(blen)
        if blen < _MIN_BODY_CHARS:
            empty += 1
        elif blen < _THIN_BODY_CHARS:
            thin += 1
        meta_path = md.with_suffix(".meta.json")
        if not meta_path.exists():
            core_ko += 1
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            core_ko += 1
            continue
        if not all(meta.get(k) for k in _CORE_META):
            core_ko += 1
        if not meta.get("category"):
            no_category += 1
        if meta.get("sha256"):
            shas.append(meta["sha256"])

    raw = base.RAW_DIR / key
    raw_files = list(raw.glob("**/*")) if raw.exists() else []

    return {
        "md": len(md_files), "meta": len(meta_files),
        "empty": empty, "thin": thin, "core_ko": core_ko, "no_category": no_category,
        "body_min": min(body_lens) if body_lens else 0,
        "body_avg": sum(body_lens) // len(body_lens) if body_lens else 0,
        "shas": shas,
        "raw_files": len([f for f in raw_files if f.is_file()]),
    }


def run() -> int:
    manifest = base.load_manifest()
    print("=" * 72)
    print("VALIDATION DE LA COLLECTE (lecture seule)")
    print("=" * 72)

    all_shas: dict[str, list[str]] = defaultdict(list)
    cat_totals: Counter = Counter()      # agrege depuis le catalogue (source de verite)
    total_md = total_empty = total_thin = total_core_ko = total_no_cat = 0
    per_source = {}

    print(f"\n{'SOURCE':18} {'CATEGORIE':12} {'MD':>5} {'VIDES':>5} {'MAIGRES':>7} "
          f"{'SANS_CAT':>8} {'RAW':>5} {'CORPS_MOY':>9}")
    print("-" * 78)
    for key, src in SOURCES.items():
        s = _scan_source(key)
        per_source[key] = s
        total_md += s["md"]
        total_empty += s["empty"]
        total_thin += s["thin"]
        total_core_ko += s["core_ko"]
        total_no_cat += s["no_category"]
        cat_totals[src.category] += s["md"]       # categorie autoritaire du catalogue
        for sha in s["shas"]:
            all_shas[sha].append(key)
        if s["md"]:
            flag = "  <-- docs maigres" if s["thin"] else ""
            print(f"{key:18} {src.category:12} {s['md']:>5} {s['empty']:>5} "
                  f"{s['thin']:>7} {s['no_category']:>8} {s['raw_files']:>5} "
                  f"{s['body_avg']:>9}{flag}")

    dup_groups = {sha: locs for sha, locs in all_shas.items() if len(locs) > 1}
    dup_docs = sum(len(locs) for locs in dup_groups.values())

    print("\n" + "-" * 78)
    print("TOTAUX PAR CATEGORIE (categorie autoritaire du catalogue)")
    for cat, n in sorted(cat_totals.items()):
        print(f"  {cat:14} {n:>6} docs")
    print(f"  {'SOMME':14} {sum(cat_totals.values()):>6} docs")

    print("\n" + "-" * 78)
    print("CONTROLES")
    print(f"  Documents .md sur disque               : {total_md}")
    print(f"  Somme des categories                   : {sum(cat_totals.values())}")
    print(f"  Ecart (md - somme categories)          : {total_md - sum(cat_totals.values())}")
    print(f"  Documents vides (< {_MIN_BODY_CHARS} car. de corps)    : {total_empty}")
    print(f"  Documents maigres ({_MIN_BODY_CHARS}-{_THIN_BODY_CHARS} car.)        : {total_thin}")
    print(f"  Provenance de base incomplete (core)   : {total_core_ko}")
    print(f"  Meta sans champ 'category' (ancien fmt) : {total_no_cat}")
    print(f"  Groupes de doublons SHA256             : {len(dup_groups)}")
    print(f"  Documents impliques dans un doublon    : {dup_docs}")

    print("\n" + "-" * 78)
    print("COHERENCE AVEC LE MANIFEST")
    mism = 0
    for key, s in per_source.items():
        mdisk = manifest.get(key, {}).get("docs_on_disk")
        if mdisk is not None and mdisk != s["md"]:
            print(f"  {key}: manifest={mdisk} vs disque={s['md']}  <-- ecart")
            mism += 1
    print(f"  Sources en ecart avec le manifest      : {mism}")

    # Pret pour l'ingestion = .md non vide avec du texte reel (le meta n'est PAS
    # requis par add_document, qui lit le contenu du .md et le domaine).
    ready = total_md - total_empty - total_core_ko
    rich = ready - total_thin
    print("\n" + "=" * 78)
    print(f"DOCUMENTS REELLEMENT PRETS POUR L'INGESTION : {ready}")
    print(f"  = {total_md} .md, moins {total_empty} vides et "
          f"{total_core_ko} a provenance de base incomplete.")
    print(f"  Dont {total_thin} maigres (contenu pauvre, ex. redirections/stubs) "
          f"-> {rich} docs riches.")
    print(f"  Dont {total_no_cat} ont un meta sans 'category' (contenu intact, "
          "indexable ; provenance a rafraichir).")
    print("  Rappel : collecte != indexation. Rien n'a ete indexe dans le RAG.")
    print("=" * 78)

    if dup_groups:
        print("\nExemples de doublons (meme corps) :")
        for sha, locs in list(dup_groups.items())[:5]:
            print(f"  {sha[:12]}... dans {len(locs)} fichiers ({', '.join(sorted(set(locs)))})")
    return 0

"""Découpage de texte en fragments pour l'indexation.

Stratégie : on regroupe des paragraphes jusqu'à `max_chars` ; un paragraphe
trop long est coupé sur les fins de phrase, puis sur les espaces en dernier
recours. Chaque fragment reprend la fin du précédent (`overlap_chars`) pour ne
pas perdre le contexte à la frontière.
"""
import re
from dataclasses import dataclass

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")


@dataclass(frozen=True)
class Chunk:
    index: int
    content: str


def _split_long(paragraph: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(paragraph):
        while len(sentence) > max_chars:  # phrase géante : coupe sur un espace
            cut = sentence.rfind(" ", 0, max_chars)
            cut = cut if cut > 0 else max_chars
            if current:
                pieces.append(current)
                current = ""
            pieces.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        candidate = f"{current} {sentence}".strip()
        if len(candidate) > max_chars and current:
            pieces.append(current)
            current = sentence
        else:
            current = candidate
    if current:
        pieces.append(current)
    return [p for p in pieces if p]


def chunk_text(text: str, max_chars: int = 1500, overlap_chars: int = 200) -> list[Chunk]:
    if max_chars < 100:
        raise ValueError("max_chars doit être >= 100")
    if not 0 <= overlap_chars < max_chars // 2:
        raise ValueError("overlap_chars doit être compris entre 0 et max_chars/2")

    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text.replace("\r\n", "\n")) if p.strip()]
    units: list[str] = []
    for p in paragraphs:
        p = re.sub(r"[ \t]+", " ", p)
        units.extend(_split_long(p, max_chars - overlap_chars) if len(p) > max_chars - overlap_chars else [p])

    bodies: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n\n{unit}" if current else unit
        if len(candidate) > max_chars - overlap_chars and current:
            bodies.append(current)
            current = unit
        else:
            current = candidate
    if current:
        bodies.append(current)

    chunks: list[Chunk] = []
    for i, body in enumerate(bodies):
        if i > 0 and overlap_chars:
            tail = bodies[i - 1][-overlap_chars:]
            space = tail.find(" ")
            tail = tail[space + 1:] if 0 <= space < len(tail) - 1 else tail
            body = f"{tail}\n\n{body}"
        chunks.append(Chunk(index=i, content=body))
    return chunks

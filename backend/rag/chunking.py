"""Découpage de texte en fragments pour l'indexation.

1. Le texte est d'abord découpé en sections sur les titres Markdown (`#`…`######`).
2. Chaque section est découpée en fragments : paragraphes regroupés jusqu'à
   `max_chars` ; un paragraphe trop long est coupé sur les fins de phrase, puis
   sur les espaces en dernier recours ; chaque fragment reprend la fin du
   précédent de la même section (`overlap_chars`).
3. Chaque fragment est préfixé par son contexte « Titre › Section › Sous-section »,
   encodé avec le texte : la recherche sait de quoi parle le fragment même
   s'il ne le répète pas.
"""
import re
from dataclasses import dataclass

_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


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


def _sections(text: str) -> list[tuple[list[str], str]]:
    """[(chemin de titres, corps)], en ignorant les « titres » dans les blocs de code."""
    out: list[tuple[list[str], str]] = []
    stack: list[tuple[int, str]] = []
    body: list[str] = []
    in_code = False

    def flush():
        content = "\n".join(body).strip()
        if content:
            out.append(([h for _, h in stack], content))
        body.clear()

    for line in text.replace("\r\n", "\n").split("\n"):
        if _FENCE.match(line):
            in_code = not in_code
        m = None if in_code else _HEADING.match(line)
        if m:
            flush()
            level = len(m.group(1))
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, m.group(2).strip()))
        else:
            body.append(line)
    flush()
    return out


def _chunk_plain(text: str, max_chars: int, overlap_chars: int) -> list[str]:
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    units: list[str] = []
    limit = max_chars - overlap_chars
    for p in paragraphs:
        p = re.sub(r"[ \t]+", " ", p)
        units.extend(_split_long(p, limit) if len(p) > limit else [p])

    bodies: list[str] = []
    current = ""
    for unit in units:
        candidate = f"{current}\n\n{unit}" if current else unit
        if len(candidate) > limit and current:
            bodies.append(current)
            current = unit
        else:
            current = candidate
    if current:
        bodies.append(current)

    result: list[str] = []
    for i, body in enumerate(bodies):
        if i > 0 and overlap_chars:
            tail = bodies[i - 1][-overlap_chars:]
            space = tail.find(" ")
            tail = tail[space + 1:] if 0 <= space < len(tail) - 1 else tail
            body = f"{tail}\n\n{body}"
        result.append(body)
    return result


def chunk_text(text: str, max_chars: int = 1500, overlap_chars: int = 200, title: str | None = None) -> list[Chunk]:
    if max_chars < 100:
        raise ValueError("max_chars doit être >= 100")
    if not 0 <= overlap_chars < max_chars // 2:
        raise ValueError("overlap_chars doit être compris entre 0 et max_chars/2")

    chunks: list[Chunk] = []
    for path, body in _sections(text):
        context = " › ".join(([title] if title else []) + path)
        prefix = f"{context}\n\n" if context else ""
        budget = max(max_chars - len(prefix), max_chars // 2)
        overlap = min(overlap_chars, budget // 2 - 1) if overlap_chars else 0
        for piece in _chunk_plain(body, budget, overlap):
            chunks.append(Chunk(index=len(chunks), content=prefix + piece))
    return chunks

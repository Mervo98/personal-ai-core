"""Extraction de texte depuis HTML et PDF.

Dépendances optionnelles :
  - beautifulsoup4 + lxml : extraction HTML propre (sinon : stdlib html.parser)
  - pymupdf : extraction PDF

Les deux fonctions principales retournent du texte brut, prêt à être chunké.
"""
import re
from html.parser import HTMLParser
from pathlib import Path

_MULTI_NL = re.compile(r"\n{3,}")
_MULTI_SP = re.compile(r"[ \t]+")


class _SimpleHTMLExtractor(HTMLParser):
    """Extracteur minimal via la stdlib — utilisé si beautifulsoup4 n'est pas installé."""

    SKIP_TAGS = frozenset({"script", "style", "nav", "footer", "header", "noscript", "svg", "meta", "link"})

    def __init__(self):
        super().__init__()
        self._parts: list[str] = []
        self._skip_depth = 0

    def handle_starttag(self, tag, _):
        if tag in self.SKIP_TAGS:
            self._skip_depth += 1
        if tag in ("br", "p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"):
            self._parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP_TAGS:
            self._skip_depth = max(0, self._skip_depth - 1)
        if tag in ("p", "div", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote", "table"):
            self._parts.append("\n")

    def handle_data(self, data):
        if self._skip_depth == 0:
            self._parts.append(data)

    def get_text(self) -> str:
        raw = "".join(self._parts)
        raw = _MULTI_SP.sub(" ", raw)
        raw = _MULTI_NL.sub("\n\n", raw)
        return raw.strip()


def extract_html(html: str) -> str:
    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html, "lxml")
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
            tag.decompose()
        text = soup.get_text(separator="\n", strip=True)
    except ImportError:
        parser = _SimpleHTMLExtractor()
        parser.feed(html)
        text = parser.get_text()
    return _MULTI_NL.sub("\n\n", text).strip()


def extract_pdf(path: Path) -> str:
    try:
        import fitz  # pymupdf
    except ImportError:
        raise RuntimeError("pymupdf n'est pas installé. Installer avec : pip install pymupdf")
    doc = fitz.open(str(path))
    pages = []
    for page in doc:
        pages.append(page.get_text())
    doc.close()
    text = "\n\n".join(pages)
    return _MULTI_NL.sub("\n\n", text).strip()


def extract_from_file(path: Path) -> str:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        return extract_pdf(path)
    if suffix in (".html", ".htm"):
        return extract_html(path.read_text(encoding="utf-8", errors="replace"))
    if suffix in (".txt", ".md"):
        return path.read_text(encoding="utf-8")
    raise ValueError(f"Format non pris en charge : {suffix}")

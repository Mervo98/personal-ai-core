import pytest

from rag.chunking import chunk_text
from rag.embeddings import EMBEDDING_DIM, EmbeddingError, HashingEmbedder, to_pgvector


def test_short_text_single_chunk():
    chunks = chunk_text("Bonjour.\n\nDeuxième paragraphe.")
    assert len(chunks) == 1
    assert "Bonjour." in chunks[0].content and "Deuxième" in chunks[0].content


def test_chunks_respect_max_size_and_overlap():
    text = "\n\n".join(f"Paragraphe {i}. " + "mot " * 60 for i in range(40))
    chunks = chunk_text(text, max_chars=800, overlap_chars=100)
    assert len(chunks) > 5
    assert [c.index for c in chunks] == list(range(len(chunks)))
    assert all(len(c.content) <= 800 + 2 for c in chunks)
    # chevauchement : la fin du fragment i se retrouve au début du fragment i+1
    assert chunks[0].content[-50:].split()[-1] in chunks[1].content[:150]


def test_giant_sentence_is_split():
    chunks = chunk_text("x" * 5000, max_chars=1000, overlap_chars=0)
    assert all(len(c.content) <= 1000 for c in chunks)
    assert "".join(c.content for c in chunks) == "x" * 5000


def test_no_text_lost_without_overlap():
    words = [f"w{i}" for i in range(2000)]
    chunks = chunk_text(" ".join(words), max_chars=500, overlap_chars=0)
    assert " ".join(c.content for c in chunks).split() == words


def test_empty_text():
    assert chunk_text("  \n\n ") == []


@pytest.mark.parametrize("kw", [{"max_chars": 50}, {"max_chars": 500, "overlap_chars": 300}])
def test_invalid_parameters(kw):
    with pytest.raises(ValueError):
        chunk_text("abc", **kw)


def test_hashing_embedder_normalized_and_similar():
    e = HashingEmbedder()
    a, b, c = e.embed(["le chat dort sur le canapé", "le chat dort", "facture électricité novembre"])
    assert len(a) == EMBEDDING_DIM
    assert abs(sum(v * v for v in a) - 1) < 1e-9
    dot = lambda x, y: sum(p * q for p, q in zip(x, y))  # noqa: E731
    assert dot(a, b) > dot(a, c)


def test_to_pgvector_rejects_nan():
    assert to_pgvector([0.5, -1.0]) == "[0.5,-1]"
    with pytest.raises(EmbeddingError):
        to_pgvector([float("nan")])


def test_no_embedder_configured(monkeypatch):
    import rag.embeddings as m

    monkeypatch.setattr(m, "_cached", None)
    monkeypatch.delenv("EMBEDDING_PROVIDER", raising=False)
    with pytest.raises(EmbeddingError):
        m.get_embedder()


def test_hashing_refused_in_production(monkeypatch):
    import rag.embeddings as m

    monkeypatch.setattr(m, "_cached", None)
    monkeypatch.setenv("EMBEDDING_PROVIDER", "hashing")
    monkeypatch.setenv("APP_ENV", "production")
    with pytest.raises(EmbeddingError):
        m.get_embedder()

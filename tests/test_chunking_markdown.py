from rag.chunking import _sections, chunk_text

DOC = """# Guide

Intro du guide.

## 10. Administration

Créer un utilisateur avec cli.admin.

### Désactivation

Utiliser set-active.

```bash
# ceci n'est pas un titre
echo ok
```

## 11. Service

Unité systemd.
"""


def test_sections_follow_heading_hierarchy():
    paths = [p for p, _ in _sections(DOC)]
    assert paths == [["Guide"], ["Guide", "10. Administration"], ["Guide", "10. Administration", "Désactivation"], ["Guide", "11. Service"]]


def test_code_fence_comment_is_not_a_heading():
    body = dict((tuple(p), b) for p, b in _sections(DOC))[("Guide", "10. Administration", "Désactivation")]
    assert "# ceci n'est pas un titre" in body


def test_chunks_carry_context_prefix_and_never_mix_sections():
    chunks = chunk_text(DOC, title="Mon doc")
    assert chunks[1].content.startswith("Mon doc › Guide › 10. Administration\n\n")
    assert all(not ("Unité systemd" in c.content and "cli.admin" in c.content) for c in chunks)


def test_prefix_counts_in_size_budget():
    text = "## Section\n\n" + "\n\n".join("phrase " * 40 for _ in range(30))
    chunks = chunk_text(text, max_chars=600, overlap_chars=50, title="T" * 80)
    assert len(chunks) > 3 and all(len(c.content) <= 600 + 2 for c in chunks)


def test_plain_text_without_headings_unchanged():
    assert [c.content for c in chunk_text("Un.\n\nDeux.")] == ["Un.\n\nDeux."]

import os
import time
from pathlib import Path

import pytest

from docs_search.index import DocsError, DocsIndex, iter_docs, snippet, split_sections, tokenize

EXAMPLES = Path(__file__).resolve().parent.parent / "examples" / "docs"


def test_tokenize_keeps_identifiers_and_parts():
    toks = tokenize("Set max_tokens to v1.2 for the API")
    assert "max_tokens" in toks and "max" in toks and "tokens" in toks
    assert "v1.2" in toks and "the" not in toks


def test_split_sections_breadcrumbs_and_code_fences():
    text = "intro\n# A\none\n## B\ntwo\n```\n# not heading\n```\n# C\nthree\n"
    secs = split_sections("x.md", text)
    assert [s.heading for s in secs] == ["", "A", "A > B", "C"]
    assert "# not heading" in secs[2].text
    assert secs[2].start_line == 4 and secs[2].end_line == 8


def test_iter_docs_filters(tmp_path):
    (tmp_path / "a.md").write_text("# A")
    (tmp_path / "b.py").write_text("x")
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "c.md").write_text("x")
    (tmp_path / ".hidden").mkdir()
    (tmp_path / ".hidden" / "d.md").write_text("x")
    (tmp_path / "e.rst").write_text("x")
    (tmp_path / "pkg.egg-info").mkdir()
    (tmp_path / "pkg.egg-info" / "SOURCES.txt").write_text("x")
    assert iter_docs(tmp_path) == ["a.md", "e.rst"]
    assert iter_docs(tmp_path, exclude=["e.*"]) == ["a.md"]


def test_search_ranks_the_right_section():
    idx = DocsIndex(EXAMPLES)
    top = idx.search("how do I rotate api keys")[0][1]
    assert top.path == "guides/authentication.md" and top.heading == "Authentication > Rotating keys"
    assert idx.search("429 retry")[0][1].path == "guides/rate-limits.md"
    assert idx.search("ACME_TIMEOUT")[0][1].heading == "Acme Widgets docs > Configuration"


def test_search_prefers_heading_match_over_body_mentions(tmp_path):
    (tmp_path / "a-overview.md").write_text(
        "# Account overview\n"
        "Rotate access keys during maintenance. Operators can rotate access keys "
        "after a staff change or when a service moves across environments.\n",
        encoding="utf-8",
    )
    (tmp_path / "z-guide.md").write_text(
        "# Rotate access keys\n"
        "Create a replacement credential before revoking the old one.\n",
        encoding="utf-8",
    )

    results = DocsIndex(tmp_path).search("rotate access keys")

    assert [(section.path, section.heading) for _, section in results] == [
        ("z-guide.md", "Rotate access keys"),
        ("a-overview.md", "Account overview"),
    ]


def test_search_path_glob_and_no_match():
    idx = DocsIndex(EXAMPLES)
    assert all(s.path.startswith("guides/") for _, s in idx.search("api", 10, "guides/*"))
    assert idx.search("zzzz-nothing") == []
    assert idx.search("the and of") == []  # only stopwords


def test_index_refreshes_on_change(tmp_path):
    doc = tmp_path / "a.md"
    doc.write_text("# A\napples\n")
    idx = DocsIndex(tmp_path)
    assert idx.search("bananas") == []
    doc.write_text("# A\nbananas\n")
    os.utime(doc, ns=(time.time_ns() + 10**9, time.time_ns() + 10**9))
    assert idx.search("bananas")
    (tmp_path / "b.md").write_text("# B\ncherries\n")
    assert idx.search("cherries")[0][1].path == "b.md"
    assert idx.refresh() is False


def test_read_whole_doc_and_section():
    idx = DocsIndex(EXAMPLES)
    assert idx.read("guides/rate-limits.md").startswith("# Rate limits")
    sec = idx.read("guides/authentication.md", "OAuth")
    assert sec.startswith("## OAuth") and "Rotate" not in sec
    assert idx.read("guides/authentication.md", "Authentication > API keys").startswith("## API keys")


def test_read_errors():
    idx = DocsIndex(EXAMPLES)
    with pytest.raises(DocsError):
        idx.read("../../etc/passwd")
    with pytest.raises(DocsError):
        idx.read("missing.md")
    with pytest.raises(DocsError):
        idx.read("README.md", "No Such Heading")


def test_symlink_outside_root_is_not_readable(tmp_path, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (outside / "secret.md").write_text("# secret")
    (tmp_path / "link").symlink_to(outside)
    idx = DocsIndex(tmp_path)
    with pytest.raises(DocsError):
        idx.read("link/secret.md")


def test_bad_root():
    with pytest.raises(DocsError):
        DocsIndex(Path("/definitely/not/here"))


def test_snippet_centers_on_term():
    sec = split_sections("x.md", "# T\n" + "filler " * 100 + "needle here")[0]
    assert "needle" in snippet(sec, "needle")

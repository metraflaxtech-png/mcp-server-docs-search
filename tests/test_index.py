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


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig"])
def test_search_skips_front_matter_and_keeps_source_lines(tmp_path, encoding):
    text = "---\nslug: private-metadata\n# yaml comment\n---\nIntro text.\n# Install\nRun setup.\n"
    (tmp_path / "guide.md").write_text(text, encoding=encoding)
    idx = DocsIndex(tmp_path)

    assert idx.search("private-metadata") == []
    intro = idx.search("intro")[0][1]
    assert (intro.heading, intro.start_line, intro.end_line, intro.text) == ("", 5, 5, "Intro text.")
    install = idx.search("setup")[0][1]
    assert (install.heading, install.start_line, install.end_line) == ("Install", 6, 7)
    assert idx.read("guide.md", "Install") == "# Install\nRun setup."


@pytest.mark.parametrize("text", [
    "---\nKeep this unclosed block.",
    "Intro\n---\nKeep this between horizontal rules.\n---",
])
def test_unpaired_or_nonleading_delimiters_remain_content(text):
    section, = split_sections("guide.md", text)
    assert section.text == text
    assert section.start_line == 1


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

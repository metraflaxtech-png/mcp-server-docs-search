from pathlib import Path

from docs_search import index as idx_mod
from docs_search.index import DocsIndex


def test_incremental_refresh_rereads_only_changed_file(tmp_path: Path, monkeypatch) -> None:
    a = tmp_path / "alpha.md"
    b = tmp_path / "beta.md"
    c = tmp_path / "gamma.md"
    a.write_text("# Alpha\n\nAlpha token one.\n", encoding="utf-8")
    b.write_text("# Beta\n\nBeta token two.\n", encoding="utf-8")
    c.write_text("# Gamma\n\nGamma shared token.\n", encoding="utf-8")

    parsed: list[str] = []
    real_split = idx_mod.split_sections

    def spy_split(path: str, text: str):
        parsed.append(path)
        return real_split(path, text)

    monkeypatch.setattr(idx_mod, "split_sections", spy_split)

    index = DocsIndex(tmp_path)
    assert sorted(parsed) == ["alpha.md", "beta.md", "gamma.md"]
    parsed.clear()

    # No file changes -> zero parses.
    assert index.refresh() is False
    assert parsed == []

    # Edit only beta.md -> only beta.md is re-parsed.
    b.write_text("# Beta\n\nBeta updated delta token.\n", encoding="utf-8")
    assert index.refresh() is True
    assert parsed == ["beta.md"]
    parsed.clear()

    assert [sec.path for _, sec in index.search("delta")] == ["beta.md"]
    assert index.search("two") == []
    assert sorted(sec.path for _, sec in index.search("token")) == ["alpha.md", "beta.md", "gamma.md"]

    # Delete alpha.md -> zero parses needed, and alpha terms are removed from df/sections.
    a.unlink()
    assert index.refresh() is True
    assert parsed == []
    assert index.doc_paths == ["beta.md", "gamma.md"]
    assert index.search("alpha") == []
    assert index.df.get("alpha", 0) == 0

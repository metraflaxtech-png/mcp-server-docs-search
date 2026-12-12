import io
import json
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import pytest

from docs_search.cli import build_parser, main
from docs_search.index import DocsError, DocsIndex, iter_docs


def test_iter_docs_custom_extension(tmp_path: Path) -> None:
    (tmp_path / "guide.adoc").write_text("# Setup\n\nInstall the agent.\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes\n\nMarkdown notes.\n", encoding="utf-8")

    assert iter_docs(tmp_path, extensions=[".adoc"]) == ["guide.adoc"]
    assert iter_docs(tmp_path, extensions=["adoc"]) == ["guide.adoc"]


def test_docs_index_excludes_txt_when_extensions_overridden(tmp_path: Path) -> None:
    (tmp_path / "guide.md").write_text("# Guide\n\nSearchable markdown guide.\n", encoding="utf-8")
    (tmp_path / "scratch.txt").write_text("Searchable plain text scratchpad.\n", encoding="utf-8")

    index = DocsIndex(tmp_path, extensions=[".md"])
    assert index.doc_paths == ["guide.md"]
    assert [sec.path for _, sec in index.search("searchable")] == ["guide.md"]


def test_cli_search_supports_repeatable_ext(tmp_path: Path) -> None:
    (tmp_path / "manual.adoc").write_text("# Manual\n\nConfigure custom extension indexing.\n", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("Configure custom extension indexing in txt.\n", encoding="utf-8")

    out = io.StringIO()
    err = io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        rc = main(["search", "extension", "--root", str(tmp_path), "--ext", ".adoc"])

    assert rc == 0
    assert "manual.adoc" in out.getvalue()
    assert "notes.txt" not in out.getvalue()


def test_cli_list_supports_repeatable_ext(tmp_path: Path, capsys) -> None:
    (tmp_path / "manual.adoc").write_text("# Manual\n\nAsciiDoc notes.\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes\n\nMarkdown notes.\n", encoding="utf-8")

    assert main(["list", "--root", str(tmp_path), "--ext", ".adoc", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == [{"path": "manual.adoc", "headings": ["Manual"]}]


def test_cli_stats_supports_repeatable_ext(tmp_path: Path, capsys) -> None:
    (tmp_path / "manual.adoc").write_text("# Manual\n\nConfigure extension indexing.\n", encoding="utf-8")
    (tmp_path / "notes.md").write_text("# Notes\n\nMarkdown notes.\n", encoding="utf-8")

    assert main(["stats", "--root", str(tmp_path), "--ext", ".adoc", "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out) == {
        "documents": 1,
        "sections": 1,
        "characters": len("Configure extension indexing."),
    }


def test_cli_serve_parses_repeatable_ext() -> None:
    args = build_parser().parse_args(["serve", "--root", ".", "--ext", ".adoc", "--ext", "md"])
    assert args.ext == [".adoc", "md"]


def test_invalid_empty_extension_raises(tmp_path: Path) -> None:
    with pytest.raises(DocsError):
        DocsIndex(tmp_path, extensions=["."])

import pytest

from docs_search.cli import main
from docs_search.index import MAX_FILE_BYTES, DocsError, DocsIndex


def test_max_file_bytes_skips_by_default_and_indexes_when_raised(tmp_path, capsys):
    doc = tmp_path / "large.md"
    payload = "# Large Doc\n\nneedle_token\n"
    padding = "x" * (MAX_FILE_BYTES + 1 - len(payload.encode("utf-8")))
    doc.write_text(payload + padding, encoding="utf-8")

    # Skipped by default
    assert main(["search", "needle_token", "--root", str(tmp_path)]) == 1
    capsys.readouterr()

    # Indexed when --max-file-bytes is raised
    assert (
        main(
            [
                "search",
                "needle_token",
                "--root",
                str(tmp_path),
                "--max-file-bytes",
                str(MAX_FILE_BYTES + 1024),
            ]
        )
        == 0
    )
    out = capsys.readouterr().out
    assert "large.md" in out


@pytest.mark.parametrize("bad_value", [0, -1])
def test_max_file_bytes_rejects_non_positive(tmp_path, capsys, bad_value):
    (tmp_path / "a.md").write_text("# A\nhello\n", encoding="utf-8")
    with pytest.raises(DocsError, match="positive"):
        DocsIndex(tmp_path, max_file_bytes=bad_value)
    assert main(["list", "--root", str(tmp_path), "--max-file-bytes", str(bad_value)]) == 2
    assert "positive" in capsys.readouterr().err

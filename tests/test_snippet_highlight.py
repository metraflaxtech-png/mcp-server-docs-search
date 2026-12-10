from docs_search.index import Section, snippet


def test_snippet_highlights_matched_terms_case_insensitively() -> None:
    sec = Section("guide.md", "Keys", 1, 5, "Rotate API keys every 90 days. Old Keys stay valid.")
    out = snippet(sec, "rotate keys")
    assert out == "**Rotate** API **keys** every 90 days. Old **Keys** stay valid."


def test_snippet_leaves_backticked_identifiers_alone() -> None:
    sec = Section("guide.md", "Keys", 1, 5, "Use `rotate_keys` or `keys` to rotate keys safely.")
    out = snippet(sec, "keys")
    assert out == "Use `rotate_keys` or `keys` to rotate **keys** safely."


def test_snippet_with_no_matching_term_is_unchanged() -> None:
    sec = Section("guide.md", "Intro", 1, 3, "General overview of the project.")
    assert snippet(sec, "nonexistent") == "General overview of the project."

"""Section-level BM25 index over Markdown / text docs. Standard library only.

Docs are split into sections at Markdown headings so results point at the exact
part of a page an agent needs, not a whole file.
"""

from __future__ import annotations

import fnmatch
import math
import os
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

DOC_EXTENSIONS = (".md", ".mdx", ".markdown", ".rst", ".txt")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".next", ".cache", "site-packages"}
MAX_FILE_BYTES = 1024 * 1024
STOPWORDS = frozenset(
    "a an and are as at be but by for from has have how i if in into is it its of on or that the this to was were what when where which who why will with you your".split()
)
_TOKEN = re.compile(r"[a-z0-9]+(?:[._-][a-z0-9]+)*")
_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
_FENCE = re.compile(r"^\s*(```|~~~)")


class DocsError(Exception):
    """Expected, user-facing problem (bad path, escape attempt, unknown doc)."""


def tokenize(text: str) -> list[str]:
    """Lowercase word tokens; keeps identifiers like ``max_tokens`` and ``v1.2`` intact, plus their parts."""
    out: list[str] = []
    for tok in _TOKEN.findall(text.lower()):
        if tok in STOPWORDS:
            continue
        out.append(tok)
        if any(c in tok for c in "._-"):
            out.extend(p for p in re.split(r"[._-]", tok) if p and p not in STOPWORDS)
    return out


@dataclass
class Section:
    path: str          # repo-relative POSIX path
    heading: str       # "Install > With pip" style breadcrumb, "" for text before the first heading
    start_line: int    # 1-based
    end_line: int
    text: str
    tf: Counter = field(default_factory=Counter, repr=False)
    length: int = 0


def split_sections(path: str, text: str) -> list[Section]:
    """Split one document at Markdown headings (ignoring '#' lines inside code fences)."""
    lines = text.splitlines()
    sections: list[Section] = []
    stack: list[tuple[int, str]] = []
    body_start = 0
    if lines and lines[0].removeprefix("\ufeff").rstrip() == "---":
        for i in range(1, len(lines)):
            if lines[i].rstrip() == "---":
                body_start = i + 1
                break
    cur_heading, cur_start, buf = "", body_start + 1, []
    in_fence = False

    def flush(end: int) -> None:
        body = "\n".join(buf).strip()
        if body or cur_heading:
            sections.append(Section(path, cur_heading, cur_start, max(end, cur_start), body))

    for i in range(body_start + 1, len(lines) + 1):
        line = lines[i - 1]
        if _FENCE.match(line):
            in_fence = not in_fence
        m = None if in_fence else _HEADING.match(line)
        if m:
            flush(i - 1)
            level, title = len(m.group(1)), m.group(2).strip()
            while stack and stack[-1][0] >= level:
                stack.pop()
            stack.append((level, title))
            cur_heading = " > ".join(t for _, t in stack)
            cur_start, buf = i, []
        else:
            buf.append(line)
    flush(len(lines))
    return sections


def resolve_inside(root: Path, rel: str) -> Path:
    root = root.resolve()
    target = (root / rel).resolve()
    if target != root and root not in target.parents:
        raise DocsError(f"path escapes the docs root: {rel!r}")
    return target


def iter_docs(root: Path, exclude: list[str] | None = None) -> list[str]:
    root = root.resolve()
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".") and not d.endswith(".egg-info"))
        base = Path(dirpath)
        for name in sorted(filenames):
            full = base / name
            rel = full.relative_to(root).as_posix()
            if not name.lower().endswith(DOC_EXTENSIONS) or full.is_symlink():
                continue
            if exclude and any(fnmatch.fnmatch(rel, g) for g in exclude):
                continue
            try:
                if full.stat().st_size > MAX_FILE_BYTES:
                    continue
            except OSError:
                continue
            found.append(rel)
    return sorted(found)


class DocsIndex:
    """BM25 (k1=1.5, b=0.75) over sections. Heading words count double. Rebuilds when files change."""

    K1 = 1.5
    B = 0.75
    HEADING_WEIGHT = 2

    def __init__(self, root: Path, exclude: list[str] | None = None) -> None:
        self.root = root.resolve()
        if not self.root.is_dir():
            raise DocsError(f"docs root is not a directory: {root}")
        self.exclude = exclude or []
        self.sections: list[Section] = []
        self.df: Counter = Counter()
        self.avgdl = 0.0
        self._signature: tuple = ()
        self.refresh()

    def _current_signature(self) -> tuple:
        sig = []
        for rel in iter_docs(self.root, self.exclude):
            st = (self.root / rel).stat()
            sig.append((rel, st.st_mtime_ns, st.st_size))
        return tuple(sig)

    def refresh(self, force: bool = False) -> bool:
        """Rebuild if any doc was added, removed, or modified. Returns True if rebuilt."""
        sig = self._current_signature()
        if sig == self._signature and not force:
            return False
        sections: list[Section] = []
        for rel, _, _ in sig:
            text = (self.root / rel).read_text(encoding="utf-8", errors="replace")
            for sec in split_sections(rel, text):
                toks = tokenize(sec.text) + tokenize(sec.heading) * self.HEADING_WEIGHT + tokenize(Path(rel).stem)
                sec.tf = Counter(toks)
                sec.length = len(toks)
                sections.append(sec)
        self.sections = sections
        self.df = Counter()
        for sec in sections:
            self.df.update(sec.tf.keys())
        self.avgdl = (sum(s.length for s in sections) / len(sections)) if sections else 0.0
        self._signature = sig
        return True

    @property
    def doc_paths(self) -> list[str]:
        return [rel for rel, _, _ in self._signature]

    def search(self, query: str, top_k: int = 5, path_glob: str | None = None) -> list[tuple[float, Section]]:
        self.refresh()
        terms = list(dict.fromkeys(tokenize(query)))
        if not terms or not self.sections:
            return []
        n = len(self.sections)
        scored: list[tuple[float, Section]] = []
        for sec in self.sections:
            if path_glob and not fnmatch.fnmatch(sec.path, path_glob):
                continue
            score = 0.0
            for t in terms:
                f = sec.tf.get(t, 0)
                if not f:
                    continue
                idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                denom = f + self.K1 * (1 - self.B + self.B * sec.length / (self.avgdl or 1))
                score += idf * f * (self.K1 + 1) / denom
            if score > 0:
                scored.append((score, sec))
        scored.sort(key=lambda x: (-x[0], x[1].path, x[1].start_line))
        return scored[: max(1, top_k)]

    def read(self, rel: str, heading: str | None = None) -> str:
        target = resolve_inside(self.root, rel)
        if not target.is_file():
            raise DocsError(f"no such doc: {rel!r}")
        text = target.read_text(encoding="utf-8", errors="replace")
        if not heading:
            return text
        want = heading.strip().lower()
        for sec in split_sections(Path(rel).as_posix(), text):
            if sec.heading.lower() == want or sec.heading.lower().split(" > ")[-1] == want:
                lines = text.splitlines()[sec.start_line - 1 : sec.end_line]
                return "\n".join(lines)
        raise DocsError(f"heading {heading!r} not found in {rel}")


def snippet(sec: Section, query: str, width: int = 240) -> str:
    """A short excerpt around the first query term in the section."""
    flat = " ".join(sec.text.split())
    terms = tokenize(query)
    low = flat.lower()
    pos = min((low.find(t) for t in terms if low.find(t) >= 0), default=0)
    start = max(0, pos - width // 3)
    piece = flat[start : start + width]
    return ("…" if start else "") + piece + ("…" if start + width < len(flat) else "")

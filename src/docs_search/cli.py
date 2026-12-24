"""Command line: run the MCP server, or search from the terminal."""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

from . import __version__
from .index import DocsError, DocsIndex, MAX_FILE_BYTES, snippet
from .server import serve


def _positive_score(raw: str) -> float:
    try:
        value = float(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("min-score must be a positive finite number") from exc
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("min-score must be a positive finite number")
    return value


def _positive_count(raw: str) -> int:
    try:
        value = int(raw)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("limit must be a positive integer") from exc
    if value <= 0:
        raise argparse.ArgumentTypeError("limit must be a positive integer")
    return value


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="mcp-server-docs-search", description="MCP server that lets AI coding agents search your local Markdown docs (BM25, no dependencies).")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = p.add_subparsers(dest="command")
    s = sub.add_parser("serve", help="Run the MCP server on stdio (default)")
    s.add_argument("--root", default=".", help="Docs directory or single supported file to index (default: current directory)")
    s.add_argument("--exclude", action="append", default=None, help="Glob of docs to skip (repeatable)")
    s.add_argument("--ext", action="append", default=None, help="File extension to index, e.g. .adoc (repeatable)")
    s.add_argument("--verbose", action="store_true", help="Report skipped files and directories on stderr")
    s.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES, metavar="N", help=f"Maximum file size in bytes to index (default: {MAX_FILE_BYTES})")
    q = sub.add_parser("search", help="Search from the terminal (no MCP client needed)")
    q.add_argument("query")
    q.add_argument("--root", default=".")
    q.add_argument("--exclude", action="append", default=None)
    q.add_argument("--ext", action="append", default=None, help="File extension to index, e.g. .adoc (repeatable)")
    q.add_argument("--verbose", action="store_true", help="Report skipped files and directories on stderr")
    q.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES, metavar="N", help=f"Maximum file size in bytes to index (default: {MAX_FILE_BYTES})")
    q.add_argument("-k", "--top-k", type=int, default=5)
    q.add_argument("--min-score", type=_positive_score, default=None, help="Keep hits at or above this positive BM25 score (default: no cutoff)")
    q.add_argument("--path-glob", default=None, help="Only search docs matching this glob, e.g. 'guides/*' (default: search everything)")
    q.add_argument("--format", choices=["text", "json"], default="text", help="Output format (default: text)")
    q.add_argument("--source-refs", action="store_true", help="Include exact references for read --source-ref")
    q.add_argument("--case-sensitive", action="store_true", help="Match query terms with exact case (default: case-insensitive)")
    q.add_argument("--snippet-width", type=int, default=160, help="Maximum snippet width in characters (default: 160)")
    q.add_argument("--no-snippet", action="store_true", help="Omit snippets from search output (paths, headings and line numbers only)")
    r = sub.add_parser("read", help="Read a doc, or one section of it (no MCP client needed)")
    r.add_argument("path", help="Doc path relative to a directory root, or the selected file's basename")
    r.add_argument("--root", default=".")
    r.add_argument("--exclude", action="append", default=None)
    selector = r.add_mutually_exclusive_group()
    selector.add_argument("--heading", help="Section heading, or 'Parent > Child' breadcrumb")
    selector.add_argument("--source-ref", help="Exact reference from search --source-refs")
    r.add_argument("--format", choices=["text", "json"], default="text")
    r.add_argument("--ext", action="append", default=None, help="File extension to index, e.g. .adoc (repeatable)")
    r.add_argument("--verbose", action="store_true", help="Report skipped files and directories on stderr")
    r.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES, metavar="N", help=f"Maximum file size in bytes to index (default: {MAX_FILE_BYTES})")
    listing = sub.add_parser("list", help="List indexed documents and their headings")
    listing.add_argument("--root", default=".")
    listing.add_argument("--exclude", action="append", default=None)
    listing.add_argument("--ext", action="append", default=None, help="File extension to index, e.g. .adoc (repeatable)")
    listing.add_argument("--path-glob", help="Only list documents matching this glob")
    listing.add_argument("--limit", type=_positive_count, default=None, metavar="N", help="Print only the first N documents (default: all)")
    listing.add_argument("--format", choices=["text", "json"], default="text")
    listing.add_argument("--verbose", action="store_true", help="Report skipped files and directories on stderr")
    listing.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES, metavar="N", help=f"Maximum file size in bytes to index (default: {MAX_FILE_BYTES})")
    stats = sub.add_parser("stats", help="Summarize indexed documents, sections and characters")
    stats.add_argument("--root", default=".")
    stats.add_argument("--exclude", action="append", default=None)
    stats.add_argument("--ext", action="append", default=None, help="File extension to index, e.g. .adoc (repeatable)")
    stats.add_argument("--path-glob", default=None, help="Only count documents matching this glob, e.g. 'guides/*' (default: count everything)")
    stats.add_argument("--format", choices=["text", "json"], default="text")
    stats.add_argument("--max-file-bytes", type=int, default=MAX_FILE_BYTES, metavar="N", help=f"Maximum file size in bytes to index (default: {MAX_FILE_BYTES})")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    on_skip = (
        (lambda rel, reason: print(f"skipped {rel} ({reason})", file=sys.stderr))
        if getattr(args, "verbose", False)
        else None
    )
    try:
        index = DocsIndex(
            Path(getattr(args, "root", ".")),
            getattr(args, "exclude", None),
            extensions=getattr(args, "ext", None),
            on_skip=on_skip,
            max_file_bytes=getattr(args, "max_file_bytes", MAX_FILE_BYTES),
        )
    except DocsError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if args.command == "stats":
        stats = index.stats(getattr(args, "path_glob", None))
        if args.format == "json":
            print(json.dumps(stats, indent=2))
        else:
            for name, count in stats.items():
                print(f"{name.capitalize()}: {count}")
        return 0
    if args.command == "list":
        docs = index.list_docs(args.path_glob)
        if args.limit is not None:
            docs = dict(list(docs.items())[:args.limit])
        if args.format == "json":
            print(json.dumps([{"path": path, "headings": headings}
                              for path, headings in docs.items()], indent=2))
        elif docs:
            for path, headings in docs.items():
                print(path)
                for heading in headings:
                    print(f"  - {heading}")
        else:
            print("(no docs found)")
        return 0
    if args.command == "read":
        try:
            info = (index.read_info(args.path, args.heading) if args.source_ref is None
                    else index.read_source(args.path, args.source_ref))
        except DocsError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(json.dumps(info, indent=2))
        else:
            print(info["text"].rstrip("\n") + "\n", end="")
        return 0
    if args.command == "search":
        if args.snippet_width <= 0:
            print("error: --snippet-width must be a positive integer", file=sys.stderr)
            return 2
        hits, total = index.search_with_total(args.query, args.top_k, args.path_glob, min_score=args.min_score, case_sensitive=args.case_sensitive)
        if args.format == "json":
            print(json.dumps(
                {"total_hits": total, "hits": [
                    {
                        "path": sec.path,
                        "heading": sec.heading,
                        "start_line": sec.start_line,
                        "end_line": sec.end_line,
                        "score": round(score, 2),
                        **({} if args.no_snippet else {"snippet": snippet(sec, args.query, args.snippet_width, case_sensitive=args.case_sensitive)}),
                        **({"source_ref": sec.source_ref} if args.source_refs else {}),
                    }
                    for score, sec in hits
                ]},
                indent=2,
            ))
            return 0 if hits else 1
        if not hits:
            print("No matching sections.")
            return 1
        print(f"Showing {len(hits)} of {total} hits")
        for rank, (score, sec) in enumerate(hits, 1):
            print(f"{rank}. {sec.path}:{sec.start_line}  [{sec.heading or '(top of file)'}]  score={score:.2f}")
            if not args.no_snippet:
                print(f"   {snippet(sec, args.query, args.snippet_width, case_sensitive=args.case_sensitive)}")
            if args.source_refs:
                print(f"   source_ref: {sec.source_ref}")
        return 0
    print(f"mcp-server-docs-search: indexed {len(index.doc_paths)} docs, {len(index.sections)} sections under {index.root}", file=sys.stderr)
    serve(index)
    return 0

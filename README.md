# mcp-server-docs-search

**MCP server (Model Context Protocol) that lets Claude Code, Cursor, and other AI agents search your project's local Markdown docs. BM25 ranking, section-level results with line numbers, zero dependencies, no embeddings or API keys.**

[![CI](https://github.com/metraflaxtech-png/mcp-server-docs-search/actions/workflows/ci.yml/badge.svg)](https://github.com/metraflaxtech-png/mcp-server-docs-search/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)
![MCP](https://img.shields.io/badge/MCP-stdio%20server-8A2BE2)

Your agent should read *your* docs before it guesses. Point this server at a `docs/` folder (or the whole repo) and the agent gets four tools: search the docs, read one section, list what exists, and summarize the index (`index_stats`). Results are **sections** (split at headings), so the agent pulls 10 relevant lines instead of a 600-line page.

## Quick start (under a minute)

```bash
pipx install git+https://github.com/metraflaxtech-png/mcp-server-docs-search.git
# or: uvx --from git+https://github.com/metraflaxtech-png/mcp-server-docs-search.git mcp-server-docs-search --help
```

**Claude Code**

```bash
claude mcp add docs-search -- mcp-server-docs-search serve --root ./docs
```

**Cursor** (`.cursor/mcp.json`)

```json
{
  "mcpServers": {
    "docs-search": {
      "command": "mcp-server-docs-search",
      "args": ["serve", "--root", "./docs"]
    }
  }
}
```

**Claude Desktop / other MCP clients**: same `command` and `args`, with an absolute `--root`.

Try it without an MCP client:

```bash
mcp-server-docs-search search "how do I rotate api keys" --root ./docs
```

## Example output

Against the sample docs in [`examples/docs`](examples/docs):

```text
$ mcp-server-docs-search search "how do I rotate api keys" --root examples/docs -k 3
Showing 3 of 4 hits
1. guides/authentication.md:7  [Authentication > Rotating keys]  score=6.37
   Rotate keys every 90 days. Old keys keep working for 24 hours after rotation so deploys do not break.
2. guides/authentication.md:3  [Authentication > API keys]  score=5.05
   Create an API key in the dashboard under Settings > Keys. Send it in the `Authorization: Bearer <key>` header.
3. guides/rate-limits.md:1  [Rate limits]  score=1.70
   Every API key gets 600 requests per minute. When you go over, the API returns HTTP 429 with a `Retry-After` header.
```

To inspect the index, run `mcp-server-docs-search list --root ./docs`. It prints
each document path and its headings. Use `--path-glob 'guides/*'` to select paths,
repeat `--exclude` to skip files, or add `--format json` for an array of
`{path, headings}` objects (an empty index returns `[]`).

Use `mcp-server-docs-search stats --root ./docs` for a summary without listing paths:

```text
Documents: 4
Sections: 14
Characters: 927
```

Add `--format json` for `{"documents": 4, "sections": 14, "characters": 927}`.
`--root` accepts a directory or one supported file; repeat `--exclude` as with
search. Empty or fully excluded indexes succeed with zero counts. Each call
refreshes the index before counting. `characters` counts Unicode characters in
stored section text after section splitting and text cleanup; it excludes
heading delimiter lines and trimmed whitespace, includes retained code, and is
neither a raw file byte count nor a model token estimate. The counts above are
for `examples/docs`.

Search text and `search_docs` report `Showing N of M hits` before the ranked results, highlighting matched query terms in snippets as `**term**` (leaving inline code spans untouched). The total counts matching sections after `path_glob` and `min_score` filtering, before the `top_k` limit; ranking and hit records are unchanged. MCP also exposes the count as `structuredContent.total_hits` (including zero when no sections match).

For scripts and editor integrations, `search --format json` returns an object with `total_hits` and `hits`. Each hit keeps `path`, `heading`, `start_line`, `end_line`, `score`, and `snippet`. No matches returns `{"total_hits": 0, "hits": []}` and exits with status 1.

**JSON migration:** search previously returned a bare array. Read the `hits` property instead (for example, change `jq '.[].path'` to `jq '.hits[].path'`). The `list --format json` array format is unchanged.

```bash
mcp-server-docs-search search "how do I rotate api keys" --root ./docs --format json
```

To limit results to part of the tree, `--path-glob` passes a glob (matched against paths relative to `--root`) through to the search — the same filter the `search_docs` MCP tool accepts as `path_glob`. Without it, everything is searched:

```bash
mcp-server-docs-search search "api keys" --root ./docs --path-glob "guides/*"
```

It works with both `--format text` and `--format json`. A glob that matches nothing prints `No matching sections.` (or `{"total_hits": 0, "hits": []}` with `--format json`) and exits with status 1.

Use `--snippet-width` (default `160`) to control the maximum snippet length in both `--format text` and `--format json`.

Search is case-insensitive by default. Add `--case-sensitive` (or `case_sensitive: true` on `search_docs`) to match query terms with exact case, so `AND` the operator does not match `and` in prose:

```bash
mcp-server-docs-search search "AND" --root ./docs --case-sensitive
```

To drop weak hits, set a positive finite BM25 cutoff with `--min-score` (or
`min_score` on `search_docs`). Scores equal to the threshold are kept; leaving
it unset preserves the current results. Filtering uses the full score before
display rounding. If every hit is filtered out, CLI search uses its normal
no-match response (exit 1, or `{"total_hits": 0, "hits": []}` with `--format json`); MCP returns
`No matching sections.` without an error.

```bash
mcp-server-docs-search search "api keys" --root ./docs --min-score 2.5
```

Read a whole doc, or just one section, from the terminal (same as the `read_doc` tool):

```bash
mcp-server-docs-search read guides/rate-limits.md --root ./docs
mcp-server-docs-search read guides/rate-limits.md --root ./docs --heading "Retrying"
```

`--heading` takes a section heading or a `Parent > Child` breadcrumb. A missing doc or heading prints `error: ...` and exits with code 2.

`--root` also accepts one supported documentation file (`.md`, `.mdx`,
`.markdown`, `.rst`, or `.txt`). Only that file is indexed; result paths and
`read` arguments use its basename. Sibling files cannot be read through this
root. The same size and `--exclude` filters apply as for a directory root.
Missing roots and unsupported file types produce a clear error (exit code 2).

```bash
mcp-server-docs-search search "api keys" --root ./docs/guide.md
mcp-server-docs-search list --root ./docs/guide.md
mcp-server-docs-search read guide.md --root ./docs/guide.md
mcp-server-docs-search serve --root ./docs/guide.md
```


`read_doc` over stdio, fetching just one section:

```text
> {"jsonrpc":"2.0","id":2,"method":"tools/call","params":{"name":"read_doc","arguments":{"path":"guides/rate-limits.md","heading":"Retrying"}}}
< {"jsonrpc":"2.0","id":2,"result":{"content":[{"type":"text","text":"## Retrying\n\nBack off exponentially and respect `Retry-After`. Batch endpoints count as one request."}],"isError":false}}
```

## Tools

| Tool | Arguments | What it returns |
| --- | --- | --- |
| `search_docs` | `query`, `top_k` (default 5), `path_glob`, `snippet_width` (default 240), `min_score` (optional positive score), `case_sensitive` (default false) | Total hit count and ranked sections: `path:start-end [Heading > Sub]`, score, snippet |
| `read_doc` | `path`, optional `heading` | The whole doc, or one section by heading or `Parent > Child` breadcrumb |
| `list_docs` | optional `path_glob` | Every indexed doc and its section headings |
| `index_stats` | None | JSON document, section and stored-section character counts for the current root/exclusions |

## How it works

- Indexes `.md`, `.mdx`, `.markdown`, `.rst`, and `.txt` under `--root` by default (use repeatable `--ext`, e.g. `--ext .adoc`, on `serve` or `search` to override), skipping hidden folders, `node_modules`, virtualenvs, build output, and files over 1 MB (pass `--verbose` to `serve`, `search`, `read`, or `list` to report skipped paths and reasons on stderr).
- Skips leading YAML front matter delimited by `---` when indexing, preserving the original line numbers, and uses a front matter `title:` as the opening section's heading when present.
- Strips HTML comments (`<!-- ... -->`, including multi-line ones) when indexing, so hidden notes and `{#anchors}` never match a search. Line numbers still match the source file.
- Treats Markdown image alt text (and an optional title) as searchable words when indexing, so a term that only appears in a figure like `![Rotate access keys](images/rotate.png)` finds the page. The image path itself is not indexed, the source file is unchanged, and line numbers still match.
- Excludes fenced code blocks (backticks or tildes, including language tags) from scoring, while preserving code in section text and `read` output. A closing fence must use the same marker and be at least as long as its opener; shorter or different markers stay inside the block. Fence indentation is relative to its list item when nested in a list. An unclosed fence excludes code until its list container ends or the document ends. Unfenced indented code stays searchable.
- Splits `.rst` files at underlined section headings and Markdown files (`.md`, `.mdx`, `.markdown`) at both ATX (`# Heading`) and Setext (underlined) headings. Headings inside fenced code blocks are ignored, and standalone horizontal rules are not treated as headings. Results include the heading breadcrumb.
- Ranks with BM25 (k1 = 1.5, b = 0.75). Heading words count double, and identifiers like `max_tokens` match both whole and in parts.
- Re-indexes automatically when a doc is added, removed, or edited, so the agent never searches stale docs.
- Read-only, local, no network calls. Paths that escape the root, including through symlinks, are refused.

## FAQ

**Why BM25 instead of embeddings / vector search?**
For project docs, the words people search with (function names, config keys, error codes) usually appear in the docs verbatim, and keyword ranking handles that well with zero setup: no model download, no API key, no vector database. Hybrid ranking is a welcome contribution; see the issues.

**How do I give Claude Code access to my documentation?**
Run `claude mcp add docs-search -- mcp-server-docs-search serve --root ./docs` in your project, then ask Claude a question about your project. It can call `search_docs` and `read_doc`.

**Is this RAG?**
It is the retrieval half of RAG, exposed as tools so the agent decides when to search. The agent's model does the generation.

**How big a docs folder can it handle?**
It keeps the index in memory and rebuilds when files change. That is comfortable for typical project docs (hundreds of files). Very large doc sets would benefit from incremental re-indexing, which is an open issue.

**Does it work with Windsurf, Zed, VS Code, or other MCP clients?**
Any client that runs MCP servers over stdio should work. It implements `initialize`, `ping`, `tools/list`, and `tools/call` (protocol versions 2025-06-18, 2025-03-26, 2024-11-05).

## Development

```bash
python3 -m pip install -e ".[dev]"
python3 -m pytest
```

CI runs the tests on Python 3.10–3.13 plus a real stdio smoke test. See [CONTRIBUTING.md](CONTRIBUTING.md) and the [good first issues](https://github.com/metraflaxtech-png/mcp-server-docs-search/labels/good%20first%20issue). Questions or ideas? Open a [discussion](https://github.com/metraflaxtech-png/mcp-server-docs-search/discussions). Please follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## Contributors

Thanks to everyone who has contributed:

- [@Sonike](https://github.com/Sonike) — skip YAML front matter when indexing
- [@chenxiaokeng666-prog](https://github.com/chenxiaokeng666-prog) — underlined reStructuredText section headings
- [@suirindo](https://github.com/suirindo) — ranking test for multi-word headings
- [@hasan2733](https://github.com/hasan2733) — `search --format json`, HTML comment stripping, `--path-glob`, image alt-text indexing, the `read` CLI command, and `--case-sensitive` search
- [@Abh-ui925](https://github.com/Abh-ui925) — Setext Markdown headings
- [@s1reyash](https://github.com/s1reyash) — `search --snippet-width`
- [@Divyanshgupta2580](https://github.com/Divyanshgupta2580) — optional `snippet_width` on the `search_docs` tool
- [@dipesh-singh07](https://github.com/dipesh-singh07) — `list` CLI command, the repeatable `--ext` option, front matter `title:` as the opening section heading, and `--verbose` skipped-file reporting
- [@mangeshraut712](https://github.com/mangeshraut712) — CommonMark-accurate fenced-code scoring (including blockquotes), single-file `--root`, `search --min-score`, search hit totals, and `stats` / `index_stats`

## License

[MIT](LICENSE) © 2026 Sangram More

## More from metraflaxtech-png

- [claude-code-hooks-starter](https://github.com/metraflaxtech-png/claude-code-hooks-starter): tested Claude Code hooks that block secret-file edits, auto-format after edits, and run tests on Stop
- [mcp-server-test-runner](https://github.com/metraflaxtech-png/mcp-server-test-runner): MCP server that lets AI coding agents run your tests (pytest, go test, cargo, Jest, Vitest) and get structured failures
- [agent-toolbelt](https://github.com/metraflaxtech-png/agent-toolbelt): ready-to-use skills, rules, and prompts for AI coding agents (Claude Code, Cursor, AGENTS.md)
- [prompttest](https://github.com/metraflaxtech-png/prompttest): regression-test LLM prompts with YAML suites in CI
- [mcp-server-repo-context](https://github.com/metraflaxtech-png/mcp-server-repo-context): MCP server giving Claude Code and Cursor token-budgeted repo context
- [agents-md-sync](https://github.com/metraflaxtech-png/agents-md-sync): one source for AGENTS.md, CLAUDE.md, Cursor rules, and Copilot instructions
- [llm-tool-schema-lint](https://github.com/metraflaxtech-png/llm-tool-schema-lint): lint LLM function-calling and MCP tool schemas before your model sees them
- [mcp-server-git-history](https://github.com/metraflaxtech-png/mcp-server-git-history): MCP server giving AI coding agents read-only git history (blame, line history, churn)

<div align="center">
  <img src="assets/mark.svg" width="48" height="48" alt="">
  <h1>Docs Search</h1>

  [![CI](https://github.com/metraflaxtech-png/mcp-server-docs-search/actions/workflows/ci.yml/badge.svg)](https://github.com/metraflaxtech-png/mcp-server-docs-search/actions/workflows/ci.yml)
  [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
  ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue)
  ![Dependencies: none](https://img.shields.io/badge/dependencies-none-brightgreen)

  **Find the section. Open that exact section.**

  <img src="assets/hero.svg" width="1040" alt="Docs Search opens the exact pip changelog match at line 49 instead of a different section at line 15.">
</div>

Your agent should read *your* docs before it guesses. Point this server at a `docs/` folder (or the whole repo) and the agent gets four tools: search the docs, read one section, list what exists, and summarize the index (`index_stats`). Results are **sections** (split at headings), so the agent pulls 10 relevant lines instead of a 600-line page.

<!-- mcp-name: io.github.metraflaxtech-png/mcp-server-docs-search -->

## Quick start (under a minute)

Install the [v0.5.0 release wheel](https://github.com/metraflaxtech-png/mcp-server-docs-search/releases/tag/v0.5.0) with `uv` (no source build):

```bash
uv tool install https://github.com/metraflaxtech-png/mcp-server-docs-search/releases/download/v0.5.0/mcp_server_docs_search-0.5.0-py3-none-any.whl
mcp-server-docs-search --version
```

If the command is not on your PATH yet, run `uv tool update-shell` and open a new shell.

To install or try the development version from source instead:

```bash
pipx install git+https://github.com/metraflaxtech-png/mcp-server-docs-search.git
# or: uvx --from git+https://github.com/metraflaxtech-png/mcp-server-docs-search.git mcp-server-docs-search --help
```

**CLI registration**

```bash
claude mcp add docs-search -- mcp-server-docs-search serve --root ./docs
```

**JSON configuration** (for example, `.cursor/mcp.json`)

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

**Other stdio clients**: same `command` and `args`, with an absolute `--root`.

Try it without an MCP client:

```bash
mcp-server-docs-search search "how do I rotate api keys" --root ./docs
```

## Try the pip changelog demo

Pip has two nearby sections titled **Bug Fixes**. A heading-only read opens the
one at line 15; a search for `2.0rc1` finds pip 26.0 at line 49 instead. A source
reference opens that exact hit. If the document changes, it asks you to search
again instead of silently opening neighboring text.

From an empty directory, run these commands in a POSIX shell with curl and Python 3.10+.
No Git checkout or MCP client is needed. The script fetches the [pinned pip changelog](https://github.com/pypa/pip/blob/5fe4ea4f24cd9756316a4b5ef05daa15d84f7d0c/NEWS.rst#L49)
into a temporary directory.

```sh
python3 -m venv .venv
. ./.venv/bin/activate
python -m pip install --no-index --no-deps https://github.com/metraflaxtech-png/mcp-server-docs-search/releases/download/v0.5.0/mcp_server_docs_search-0.5.0-py3-none-any.whl
curl -fsSL https://raw.githubusercontent.com/metraflaxtech-png/mcp-server-docs-search/v0.5.0/examples/pip-source-ref.sh -o pip-source-ref.sh
sh pip-source-ref.sh
```

Use `search --source-refs` and pass the returned path and reference to
`read --source-ref`. Over MCP, set `source_refs: true` on `search_docs`, then
pass the hit's `path` and `source_ref` to `read_doc`. Existing commands still
work without references.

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

More commands (`list`, `stats`, `read`, JSON output, filters, single-file roots, raw stdio examples) are in the [CLI reference](docs/cli.md).

## Tools

| Tool | Arguments | What it returns |
| --- | --- | --- |
| `search_docs` | `query`, `top_k` (default 5), `path_glob`, `snippet_width` (default 240), `min_score` (optional positive score), `case_sensitive` (default false), `source_refs` (default false) | Total hit count and ranked sections: `path:start-end [Heading > Sub]`, score, snippet |
| `read_doc` | `path`, optional `heading` or `source_ref` | The whole doc, a heading, or the exact search match |
| `list_docs` | optional `path_glob` | Every indexed doc and its section headings |
| `index_stats` | None | JSON document, section and stored-section character counts for the current root/exclusions |

## How it works

- Indexes `.md`, `.mdx`, `.markdown`, `.rst`, and `.txt` under `--root` by default (use repeatable `--ext`, e.g. `--ext .adoc`, on `serve`, `search`, `read`, `list`, or `stats` to override), skipping hidden folders, `node_modules`, virtualenvs, build output, and files over 1 MB (`1048576` bytes by default; override with `--max-file-bytes N`, and pass `--verbose` to `serve`, `search`, `read`, or `list` to report skipped paths and reasons on stderr).
- Skips leading YAML front matter delimited by `---` when indexing, preserving the original line numbers, and uses a front matter `title:` as the opening section's heading when present.
- Strips HTML comments (`<!-- ... -->`, including multi-line ones) when indexing, so hidden notes and `{#anchors}` never match a search. Line numbers still match the source file.
- Treats Markdown image alt text (and an optional title) as searchable words when indexing, so a term that only appears in a figure like `![Rotate access keys](images/rotate.png)` finds the page. The image path itself is not indexed, the source file is unchanged, and line numbers still match.
- Excludes fenced code blocks (backticks or tildes, including language tags) from scoring, while preserving code in section text and `read` output. A closing fence must use the same marker and be at least as long as its opener; shorter or different markers stay inside the block. Fence indentation is relative to its list item when nested in a list. An unclosed fence excludes code until its list container ends or the document ends. Unfenced indented code stays searchable.
- Splits `.rst` files at underlined section headings and Markdown files (`.md`, `.mdx`, `.markdown`) at both ATX (`# Heading`) and Setext (underlined) headings. Headings inside fenced code blocks are ignored, and standalone horizontal rules are not treated as headings. Results include the heading breadcrumb.
- Ranks with BM25 (k1 = 1.5, b = 0.75). Heading words count double, and identifiers like `max_tokens` match both whole and in parts.
- Checks document modification times and sizes before searching. Only new or changed docs are parsed again; removed docs leave the index.
- Read-only, local, no network calls. Paths that escape the root, including through symlinks, are refused.

## FAQ

**Why BM25 instead of embeddings / vector search?**
For project docs, the words people search with (function names, config keys, error codes) usually appear in the docs verbatim, and keyword ranking handles that well with zero setup: no model download, no API key, no vector database. Hybrid ranking is a welcome contribution; see the issues.

**Is this RAG?**
It is the retrieval half of RAG, exposed as tools so the agent decides when to search. The agent's model does the generation.

**How big a docs folder can it handle?**
It holds parsed sections and term counts in memory. Refresh scans file signatures, reuses unchanged sections, and updates the index for added, edited, or removed files.

**Does it work with my MCP client?**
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
- [@dipesh-singh07](https://github.com/dipesh-singh07) — `list` CLI command, the repeatable `--ext` option, front matter `title:` as the opening section heading, `--verbose` skipped-file reporting, and incremental refresh
- [@mangeshraut712](https://github.com/mangeshraut712) — CommonMark-accurate fenced-code scoring (including blockquotes), single-file `--root`, `search --min-score`, search hit totals, and `stats` / `index_stats`

- [@5UM-4N](https://github.com/5UM-4N) — file-size limits and structured reads
- [@Beehtrix](https://github.com/Beehtrix) — list limits, stats filters, and custom extensions for read
- [@HoosseinRahimi](https://github.com/HoosseinRahimi) — custom extensions for list and stats
- [@wilsonccccc](https://github.com/wilsonccccc) — index listing badge

## License

[MIT](LICENSE) © 2026 Sangram More

## Glama listing

This server is listed on [Glama](https://glama.ai/mcp/servers/metraflaxtech-png/mcp-server-docs-search), where you can browse its tools, check its quality score, and try it in [MCP Inspector](https://glama.ai/mcp/inspector).

## More from metraflaxtech-png

- [llm-output-extract](https://github.com/metraflaxtech-png/llm-output-extract): extract and validate structured output from LLM replies (Markdown fences, broken JSON, XML/tool-call tags, JSON Schema checks)
- [claude-code-subagents](https://github.com/metraflaxtech-png/claude-code-subagents): ready-to-use coding subagents (code-reviewer, test-writer, doc-updater, debugger, security-auditor) plus a subagent front matter linter
- [claude-code-hooks-starter](https://github.com/metraflaxtech-png/claude-code-hooks-starter): tested hooks that block secret-file edits, auto-format after edits, and run tests on Stop
- [mcp-server-test-runner](https://github.com/metraflaxtech-png/mcp-server-test-runner): MCP server that lets AI coding agents run your tests (pytest, go test, cargo, Jest, Vitest) and get structured failures
- [agent-toolbelt](https://github.com/metraflaxtech-png/agent-toolbelt): ready-to-use skills, rules, and prompts for coding agents
- [prompttest](https://github.com/metraflaxtech-png/prompttest): regression-test LLM prompts with YAML suites in CI
- [mcp-server-repo-context](https://github.com/metraflaxtech-png/mcp-server-repo-context): MCP server for token-budgeted repo context
- [agents-md-sync](https://github.com/metraflaxtech-png/agents-md-sync): sync shared agent instructions from one file
- [llm-tool-schema-lint](https://github.com/metraflaxtech-png/llm-tool-schema-lint): lint LLM function-calling and MCP tool schemas before your model sees them
- [mcp-server-git-history](https://github.com/metraflaxtech-png/mcp-server-git-history): MCP server giving AI coding agents read-only git history (blame, line history, churn)

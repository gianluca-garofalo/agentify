# Changelog

All notable changes to this project are documented here.

## 0.3.0 (unreleased)

### What was broken (and is now fixed)

- **`.mdc` files were never loaded.** The old writer emitted Cursor-format `.mdc` files. Claude Code reads `.claude/skills/<name>/SKILL.md` — a directory format. All `.mdc` files were inert. The writer now writes the correct format.
- **`write_mcp_json` was writing to the wrong path.** Claude Code reads `.mcp.json` at the repo root, not `.claude/mcp.json`. The MCP server never connected.
- **The "pattern miner" was substring matching.** `learn/analyst.py` grepped run output for the literal strings `"pytest"` and `"ruff"` and emitted "workflow skills." Removed.
- **`verify()` returned a false green when unconfigured.** An empty `Verifier()` ran `true` and reported `passed=True`. It now fails closed (`configured=False, passed=False`).
- **CLAUDE.md claimed 9 skills and 4 agents loaded by Claude Code.** Claude Code loaded none of them. The file now states only what exists on disk.

### What was removed

- MCP server (never connected)
- `plan`, `reflect`, `memory_save`, `memory_load`, `generate_claude_config`, `write_mcp_json` tools
- `Plan`, `Task`, `ExecutionResult` models (served deleted tools)
- Pattern miner (`learn/`)
- 9 builtin skills and 4 builtin agents (restatements of existing tools)
- `CLAUDE.md` generator (`claude/claudemd.py`)

### What was added

- Census: transcript parser, six-source skill/agent/plugin enumeration, firing-mode classification, `agentify status --json`
- Memory: local markdown store with frontmatter, wikilinks, linting, and secrets scanning
- Suggest: decision tree (generate/hint/test/nothing), opener collection, memory dedup
- Trigger test scaffolding: cohort/solo scheduling, sandbox probes, diagnosis
- Closed loop: held-out split, delivery gate, bounded retry
- Pulse: watchdog diff, one-line session-start hook
- Documentation: README, CLI.md, MEMORY.md, MIGRATION.md

## 0.2.x (archived, unreleased)

The 0.2 codebase described code that never worked and was never released. It is preserved at the `v0.2-archive` tag and `archive/v0.2` branch.

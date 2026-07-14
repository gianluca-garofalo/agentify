# Migration from 0.2.x

**The 0.2 codebase was never shipped to PyPI and has been archived.** If you installed from git or used the MCP server:

## What to delete

### `.claude/*.mdc` files

The old writer emitted files like `.claude/skills/commit.mdc`. **Claude Code reads `.claude/skills/<name>/SKILL.md` (a directory with a named SKILL.md inside).** The `.mdc` files were never loaded. Delete them:

```bash
rm -f .claude/skills/*.mdc .claude/agents/*.mdc
```

### `.claude/mcp.json` pointing at `agentify serve`

The `serve` command no longer exists. If your `.claude/mcp.json` references `agentify serve`, remove it — otherwise it's a startup error every session:

```bash
rm .claude/mcp.json
```

### `.agentify/history/*.json`

No current feature reads this format. Archive or delete:

```bash
rm -rf .agentify/history/
```

## What stays

- `.claude/skills/` and `.claude/agents/` — the directory structure is correct, just remove `.mdc` files
- `CLAUDE.md` — rewrite it by hand; the generator is gone

## Archived code

The complete 0.2 source is preserved at the `v0.2-archive` tag and `archive/v0.2` branch for reference.

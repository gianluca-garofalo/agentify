# Memory

agentify keeps a local markdown store at `.agentify/memory/` in your project. It is **gitignored by default** — committing it is an explicit opt-in.

## What's stored

| Directory | Contents |
|---|---|
| `proposals/` | Every suggestion made — what, when, the evidence, the outcome, and the reason |
| `vocabulary/` | How you actually phrase things, mined from transcripts. **The single most valuable thing in the system.** |
| `inventory/` | Cached native CLI flags, builtin skills, installed plugins |
| `tests/` | Per-skill firing history, mode (prompt / state / never), verdicts over time |
| `decisions/` | Why we chose *not* to act (negative knowledge) |
| `suppressions/` | What was turned off via `skillOverrides`, and why |

## Entry format

```markdown
---
id: proposals/worktree
type: proposal
status: rejected
created: 2026-07-13
updated: 2026-07-14
sources:
  - session: <uuid>
    line: <n>
---

Body text. [[wikilinks]] by id reference other entries.
```

## How to read it

```bash
ls .agentify/memory/
cat .agentify/memory/MEMORY.md
```

## How to delete it

```bash
rm -rf .agentify/memory/
```

Memory is a cache. It will be rebuilt on the next census or suggest run. Nothing is lost that wasn't going to expire anyway (transcripts have a 30-day TTL).

## Linting

```bash
agentify memory lint        # check for broken links, orphans, missing provenance
agentify memory lint --fix  # auto-repair index
```

## Secrets

Transcripts may contain API keys and tokens. Memory entries are scanned for secrets before writing, and redacted automatically.

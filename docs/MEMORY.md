# Memory

agentify keeps a local markdown store at `.agentify/memory/` in your project. **Nothing in
agentify adds it to your `.gitignore` for you** — committing it or ignoring it is your call; add
`.agentify/` to your project's `.gitignore` yourself if you don't want it tracked. It's a
rebuildable cache either way (see "How to delete it" below).

## What's stored

Six directories are created up front (`agentify memory` / `memory lint` both ensure they exist,
and each has an entry format and lint rules). All six are written by real commands today:

| Directory | Contents | Written by |
|---|---|---|
| `proposals/` | Every suggestion made — what, when, the evidence, the outcome, and the reason | `agentify suggest` |
| `decisions/` | Why we chose *not* to act — e.g. a hint written to `CLAUDE.md` instead of a new skill, and why | `agentify suggest` (hint branch) |
| `tests/` | Per-skill trigger-test verdicts: diagnosis, collision, accepted/rejected | `agentify test` (live runs) and `agentify fix` (closed-loop delivery test) |
| `vocabulary/` | How you actually phrase things, mined verbatim from transcript user messages, with source session + message provenance | `agentify test` (every run, including `--dry-run` — mining never invokes `claude`) |
| `inventory/` | Cached native CLI flags/slash-commands, builtin skills, and installed plugins | `agentify status`, `test`, `list`, and `fix` (each recomputes and caches its own census) |
| `suppressions/` | A `skillOverrides` suppression suggestion (which skill, why, the override to apply) | `agentify fix`, when a delivery would otherwise be demoted by the listing budget |

`mine_vocabulary`/`load_vocabulary` (`agentify.memory.vocab`) and `write_inventory_entry`/
`write_suppression_entry` (`agentify.memory.store`) are the producers behind the table above; all
four are covered by their own tests, and `load_vocabulary` is also what feeds probe prompts in
`agentify test`/`fix` (the mirror guard: a probe is built from this vocabulary, organic openers,
or the skill body — never the skill's own name or description).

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

Memory is a cache. The index (`MEMORY.md`) and directories are rebuilt the next time you run
`agentify memory` (or `memory lint --fix`); every category repopulates as you keep running
`suggest`, `test`, and `fix`. Nothing is lost that wasn't going to expire anyway — Claude Code itself deletes transcript files after `cleanupPeriodDays`, which defaults to 30 days. <!-- unverifiable: Claude Code cleanupPeriodDays default -->

## Linting

```bash
agentify memory lint        # check for broken links, orphans, missing provenance
agentify memory lint --fix  # auto-repair index
```

## Secrets

Transcripts may contain API keys and tokens. Redaction is structural, not conventional: every
entry body (and extra metadata) is scanned by `agentify.memory.store.write_entry` — built on
`detect-secrets` — before it touches disk, so every producer is covered automatically rather than
relying on each one to remember to redact.

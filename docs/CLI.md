# CLI Reference

## Global flags

| Flag | Default | Description |
|---|---|---|
| `--project-dir PATH` | cwd | Project directory |
| `--corpus PATH` | `~/.claude/projects` | Transcript root override (for CI and tests) |
| `-v` / `--verbose` | | Debug logging |

## `agentify status [--json] [--team]`

Census: inventory your skills, agents, plugins, and usage. Free and instant — no API key.

- `--json`: machine-readable output (schema `agentify.census/1`)
- `--team`: committable policy view — what a teammate cloning this repo gets

## `agentify test [SKILL…] [--new PATH] [--all] [--dry-run] [--max-runs N] [--budget-minutes N] [--json]`

Trigger test: probe whether skills actually fire.

- `SKILL…`: test specific skills by name
- `--new PATH`: pre-flight an uncommitted skill before it ships
- `--all`: test everything (never the default)
- `--dry-run`: print probe count and estimated wall-clock, exit
- `--max-runs N` / `--budget-minutes N`: hard caps
- `--json`: machine-readable output

**Note:** `claude -p` uses your local OAuth token, so `test` works on a developer machine — **but not in CI.** A pipeline would need a real API key and bill real tokens.

## `agentify suggest [--json]`

Decision tree: read your history and propose skills, hints, or nothing.

- `--json`: machine-readable output

Explicit invocation only. The pulse may nudge; it never runs this.

## `agentify memory lint [--fix]`

Check memory integrity.

- `--fix`: auto-repair index drift and orphan entries
- Exit code 2 on lint errors

## `agentify list`

List your commands and skills. Commands aren't in the model's startup context, so this is how you rediscover them.

## `agentify enable [--user] [--project]`

Install the SessionStart pulse hook.

- Default: writes to `.claude/settings.local.json` (personal, not committable)
- `--user`: machine-wide (`~/.claude/settings.json`)
- `--project`: committable project-level (`.claude/settings.json`)

The pulse is free, sub-second, at most one line, only when actionable, never repeats itself, never spends or writes.

## `agentify disable`

Remove the pulse hook.

## `agentify pulse`

Internal. Run by the SessionStart hook — watchdog diff, passive re-score, at most one actionable line.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Operational error (missing input, `claude` not installed, not logged in) |
| 2 | Gate failure (`memory lint` found rot, stale number in docs) |

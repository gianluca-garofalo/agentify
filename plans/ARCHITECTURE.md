# Architecture & contracts

**Read this before implementing any plan.** The numbered plans say *what* to build and *why*; this
file pins down the shared decisions so two agents implementing two plans produce one program. If a
plan and this file disagree on an interface, **this file wins**; if they disagree on intent, the
plan wins — and report the conflict instead of silently picking.

Status of every decision here: **chosen, with rationale**. An implementer may overturn one only
with evidence (a measurement, a verified fact), and must record the overturn in
`memory/decisions/`.

---

## Target package layout (after Plan 1)

```
src/agentify/
  __init__.py
  cli.py                 # argparse. Subcommands: status, test, suggest, memory, list, enable, disable, pulse
  transcripts.py         # THE transcript parser. The only code that opens ~/.claude/projects/**
  census/
    __init__.py
    inventory.py         # Plan 2 Part A — six-source enumeration
    usage.py             # Plan 2 Part B — skillUsage merge + transcript cross-check
    classify.py          # Plan 2 Part D — firing-mode classification (the safety guardrail)
    report.py            # `agentify status` rendering, --json
  sandbox.py             # Plan 3 — CLAUDE_CONFIG_DIR probe sandbox (credentials, seeding, cleanup)
  trigger.py             # Plan 3 — arms, scheduling, scoring, diagnosis
  probes.py              # Plan 3 — probe sourcing tiers, cache, checkpoint/resume
  suggest.py             # Plan 4 — the decision tree
  loop.py                # Plan 5 — generate → test → fix → deliver, and the watchdog diff
  pulse.py               # decision 12 — the SessionStart pulse; also enable/disable hook writing
  memory/
    __init__.py
    store.py             # entries, frontmatter, MEMORY.md index
    lint.py              # `agentify memory lint`
    secrets.py           # scan/redact — the ONE module; suggest, probes, and memory all call it
  claude/
    skill.py             # writer (fixed by Plan 1): .claude/skills/<name>/SKILL.md
    agent.py             # writer (fixed by Plan 1): .claude/agents/<name>.md
  verifier.py            # kept from 0.2, fixed by Plan 1 Task 7
  models.py              # pydantic models for everything above
```

Deleted by Plan 1 and never recreated: `mcp/`, `learn/`, `memory.py` (the checkpoint one),
`claude/claudemd.py`.

**One transcript parser.** Plans 0, 2, 3, 4 all read transcripts. They import `transcripts.py`.
Nobody writes a second parser, and nobody imports `claude-code-log` (verified: its pydantic models
use `extra="ignore"` and drop `attributionSkill`).

## CLI contract

| Command | Cost | Network / LLM | Notes |
|---|---|---|---|
| `agentify status [--json]` | free, instant | none | Plan 2. The adoption story: says something true immediately. |
| `agentify test [SKILL…] [--new PATH] [--all] [--dry-run] [--max-runs N] [--budget-minutes N] [--json]` | burns the user's Claude rate limit | `claude -p` probes | Plan 3. `--all` is never the default. `--dry-run` prints probe count + estimated wall-clock and exits. `--new PATH` is the skill-author pre-flight: probe an uncommitted skill before it ships. |
| `agentify suggest [--json]` | one model call | `claude -p` | Plan 4. Explicit invocation only (the pulse may *nudge*, never run it). |
| `agentify memory lint [--fix]` | free | none | Plan 6. |
| `agentify list` | free | none | Plans 5/7 — commands aren't in the model's context; this is how a user rediscovers them. |
| `agentify enable [--user]` / `disable` | free | none | Installs/removes the **pulse** hook — decision 12. This is what "activating agentify in a project" means. |
| `agentify pulse` | free, sub-second — **by contract** | none | Internal; run by the SessionStart hook. Watchdog diff + passive re-score + at most one actionable line. Silent when there is nothing to say. |

Global flags: `--project-dir PATH` (default cwd), `--corpus PATH` (transcript root override,
default `~/.claude/projects` — this is how CI and tests point commands at the fixture corpus),
`-v/--verbose`.

**Every model interaction in v0.3 goes through the `claude` CLI on the user's OAuth token.** No
Anthropic API key is read, asked for, or documented. One channel, one quota, one credential story.
Consequence (say it in the docs, Plan 7): `agentify test` and `agentify suggest` work on a
developer machine and **do not work in CI**.

Exit codes: `0` success · `1` operational error (missing input, `claude` not installed, not logged
in — always named explicitly, never an empty result) · `2` gate failure (`memory lint` found rot,
`check_docs` found a stale number). CI keys off `2`.

## Data contracts

### `agentify status --json` (Plan 2 output, Plan 3/4 input)

**Shipped key names (machine wins — A2-6):** the implementation emits `schema_version` (not
`schema`) and `from_` (not `from`), because `from` is a reserved word and `schema` collided with
a pydantic-adjacent convention when this was implemented. This file previously pinned `schema`/
`from`; those were never shipped. Treat the block below as accurate to the actual output —
consumers and tests use `schema_version`/`from_`.

```jsonc
{
  "schema_version": "agentify.census/1",
  "generated_at": "2026-07-14T12:00:00Z",
  "coverage": {                            // transcripts expire (cleanupPeriodDays, default 30):
    "from_": "2026-06-17", "to": "2026-07-14", "sessions": 92   // every count is windowed — say so
  },
  "skills": [{
    "name": "commit",
    "source": "project | user | plugin | builtin | fired-but-absent",
    "plugin": "claude-devkit",            // null unless source == plugin
    "path": "/abs/path/SKILL.md",         // null for builtin / fired-but-absent
    "fires": 9,                            // deduplicated spans, this machine, all repos
    "invocation": {"user": 7, "model": 2, "unclassifiable": 0},
    "firing_mode": "prompt | state | never | user-only | unknown",
    "listing": "full | truncated | name-only | hidden",
    "override": "on | name-only | user-invocable-only | off | null",
    "fixable_by": ["rewrite", "override"]  // builtins: ["override"]
  }],
  "agents": [ /* name, source, path, fires */ ],
  "commands": [ /* name, source, path */ ],
  "hooks":    [ /* plugin, event, description — Plan 2 A3 */ ],
  "native":   { "flags": ["--worktree", "…"], "slash_commands": ["…"] },
  "listing_budget": { "chars_used": 0, "budget_chars": 0, "mode": "fits" },
  "warnings":  [ "…anything unclassifiable, ambiguous, or stale…" ]
}
```

### Probe result (Plan 3; one JSONL line per probe under `.agentify/runs/<run-id>.jsonl`)

```jsonc
{
  "probe_id": "…",  "arm": "control | cohort | solo",
  "skill_under_test": "commit",           // null in cohort (everything is under test)
  "prompt": "…", "tier": 1,                // 1 vocabulary | 2 organic | 3 ask-user | 4 body
  "expected": "fire | no-fire",
  "state": null,                           // or {"kind": "dirty-tree", "setup": ["…"]}
  "fired": ["commit", "check"],           // every skill that fired — the collision matrix source
  "wall_clock_s": 8.2, "model": "…", "killed_on_first_tool_call": true
}
```

Cache key for "nothing unchanged is re-run":
`sha256(description ∥ body ∥ sorted(cohort skill names+descriptions) ∥ seeded skillUsage ∥ model ∥ prompt ∥ state-spec)`.

### Memory entry (Plan 6)

```markdown
---
id: proposals/worktree          # == path relative to memory/, no extension. Unique.
type: proposal | vocabulary | inventory | test | decision | suppression
status: open | accepted | rejected | superseded   # proposals only
created: 2026-07-13
updated: 2026-07-14
sources:                        # provenance — REQUIRED for vocabulary and proposals
  - session: <uuid>, line: <n>
---
Body: human-readable markdown. [[wikilinks]] by id.
```

`MEMORY.md` index: one line per entry — `- [id] one-line summary` — regenerated by
`memory lint --fix`, never hand-sorted.

## Decisions the plans left open (settled here)

1. **Where memory lives.** `.agentify/memory/` in the project, gitignored by default. Yes, that
   means machine-global facts (native flags, user-level skills, vocabulary) are duplicated per
   project — accepted for 0.3; they are caches, and a wrong cache is refreshed by the next census.
   Revisit only if a real user has two projects and the duplication bites.
2. **`skillUsage` key merging** (Plan 2 Part B). Build the set of enabled skills with their full
   names (`plugin:name` for plugin skills, bare for project/user). For each bare key in
   `skillUsage`: if exactly one enabled skill's tail name matches → merge into it (sum
   `usageCount`, take max `lastUsedAt`, drop the bare key). Zero or multiple candidates → keep the
   bare key, set `"ambiguous": true`, and let the transcript cross-check (which has `cwd`)
   attribute it. Never report the same skill twice.
3. **What "fired" means in a probe.** Watch `--output-format stream-json` for the first `tool_use`
   block. If its tool is the skill-invocation tool (named `Skill` in current builds), read the
   skill name from its input → fired; any other tool → the model started working without a skill.
   Kill the process either way. Fallback if the event shape changed: parse the sandbox's own
   transcript for attribution records after the kill. **Verify the event shape against the
   installed CLI on day one of Plan 3 and write what you found in `memory/decisions/`.**
4. **Probe cwd.** Every probe runs in a scratch *project* directory (not the user's repo). Mapping:
   user-level skills → `$TMPCFG/skills/`; plugin material + `enabledPlugins` → `$TMPCFG`; project
   skills → `<scratch>/.claude/skills/`. State construction (dirty tree, failing test) happens in
   the scratch project. The user's real repo is never the probe cwd.
5. **Hint delivery** (Plan 4 branch 2). A hint is worthless in agentify's own memory — Claude never
   reads `.agentify/`. A hint is a proposed one-line edit to the project's `CLAUDE.md` (or
   `~/.claude/CLAUDE.md` if the need is global), inside a marked block the tool owns:
   `<!-- agentify:hints --> … <!-- /agentify:hints -->`. Shown as a diff, applied only on consent
   (never silently — Rule 5), recorded in `memory/decisions/`. Outside that block, agentify never
   edits `CLAUDE.md`.
6. **The watchdog is not a daemon** (Plan 5). It is a diff: every `agentify` command starts by
   comparing the current inventory against `memory/inventory/`, and if skills were added/removed
   or descriptions changed, it *offers* the neighbourhood re-test. Nothing runs unattended,
   nothing polls.
7. **Numbers pipeline that works in CI** (Plans 7/8 — Plan 8 Task 1 as originally written cannot
   run in CI, because CI has no `~/.claude` transcripts). Split it:
   - `plans/measurements/*.py` each print one value AND refresh their entry in
     `plans/measurements/results.json` (value, script, timestamp, corpus description). Run on the
     dev machine: `python -m plans.measurements.refresh` (or `make measure`).
   - Docs cite figures as `` `40` ([n_openers.py](plans/measurements/n_openers.py)) `` — the
     citation pattern is machine-parseable.
   - `plans/measurements/check_docs.py` needs **no transcripts**: it parses every `.md` for the
     citation pattern, compares each figure against `results.json`, counts
     `<!-- unverifiable: … -->` markers against a committed baseline, and exits `2` on any
     mismatch or growth. **This is what CI runs.**
   - CI additionally smoke-runs every measurement script against a small committed fixture corpus
     (`tests/fixtures/corpus/`) so a broken script fails loudly rather than silently printing `0`.
8. **Dependency policy.** Keep: `pydantic`. Drop: `mcp`. Add exactly two (researched July 2026,
   verified against PyPI metadata — see the appendix): `detect-secrets` and `python-frontmatter`.
   Everything else is stdlib. Further additions require a sentence of justification in the PR.
9. **Settings precedence** when the census reads the four settings files (Plan 2 A2):
   managed policy > `.claude/settings.local.json` > `.claude/settings.json` >
   `~/.claude/settings.json` — mirror Claude Code's own documented precedence; if verification
   shows otherwise, the census follows the CLI, and this line gets fixed.
10. **Passive first.** Real transcripts outrank the sandbox — no probe is scheduled for a question
    the corpus already answers. Probes are reserved for: never-fired skills, rewritten
    descriptions, generated candidates (the Plan 5 gate), and watchdog re-tests where history
    predates the change. Rewrites of already-dead skills may be validated by **deploy-and-watch**
    (apply with consent, score on real usage over ~1–2 weeks) instead of probes; generated
    artifacts never may — *never ship a dead skill*. Every `memory/tests/` verdict records
    `passive` vs `probe`.
11. **Probe model.** Plan 0 measures whether firing is model-dependent and writes the verdict to
    `memory/decisions/probe-model.md`. If Haiku agrees with the user's model on the labelled set,
    all probes default to `--model haiku`; if not, probes use the user's model and the quota caps
    are permanent. The verdict is invalidated when the user's default model or the CLI version
    changes.
12. **"Activating agentify in a project" = the pulse hook.** `agentify enable` writes a
    `SessionStart` hook running `agentify pulse` into the project's
    **`.claude/settings.local.json`** — the *personal* file — by default (`--user` for
    machine-wide). Never the committable `settings.json` unless `--project` is passed
    explicitly: a committed hook fires on every teammate's machine, and a teammate without
    agentify installed would get a hook error every session. The hook must also be a no-op, not
    an error, if `agentify` disappears from PATH (`command -v agentify >/dev/null && agentify
    pulse` or equivalent). Pulse is **free and fast by contract**: no LLM call, no probe, no
    file modified — it refreshes the watchdog inventory diff (Plan 5), re-scores passively from
    new transcripts (decision 10), and prints **at most one line, only when actionable**:
    a changed neighbourhood to re-test, a provably-dead skill worth *proposed* suppression, or a
    nudge that enough new history has accumulated for a `suggest` run (threshold configurable,
    default ~20 new sessions since the last run). SessionStart output lands in Claude's context,
    so the user can answer the nudge conversationally ("do it") and Claude runs the command.
    Everything that spends quota, creates, modifies, or suppresses remains consent-gated;
    agentify still never deletes. A nudge is one line, once — never repeated in consecutive
    sessions for the same finding (memory records that it was shown). Monitoring is opt-in,
    silent when healthy, and removable with one command.

## Implementation status vs. this file's decisions (Round 2 honesty check)

This file describes the intended design; some of it is not built yet. Recorded here rather than
silently left to be discovered:

- **Decision 10's deploy-and-watch path does not exist.** There is no code that applies a rewrite
  with consent and scores it against real usage over time instead of a probe. Every rewrite —
  including of an already-dead skill — goes back through the probe engine (`sandbox.run_probe`)
  today.
- **`probes.py` has no checkpoint/resume.** A live `test`/`fix` run that is interrupted starts
  over; there is no partial-run state saved and reloaded.
- **Decision 11's probe-model experiment is blocked.** No `memory/decisions/probe-model.md`
  verdict has been written on this machine, and Plan 0's "Experiment Zero" (validating which flag
  set makes the installed CLI auto-trigger skills headlessly at all) has not produced a
  `probe-flags.md` either — see "Known ecosystem risk" below. Every probe today runs with
  `PROBE_FLAGS` (`sandbox.py`) and the user's default model, unvalidated, and every score is
  reported as an upper bound rather than a confirmed firing rate.
- **Cohort scheduling (`trigger.py`) is `O(skills)`, not `O(prompts)`.** It runs roughly one
  cohort probe per untested skill rather than packing several skills' worth of signal into fewer
  prompts. The collision matrix this produces is real and correct; it just costs more quota per
  run than the leaner design implied elsewhere in this file.
- **Builtins are still not enumerable.** Claude Code's compiled-in skills have no file surface;
  agentify can flag a `fired-but-absent` attribution but cannot list, count, or fix them. This was
  always expected to be a hard limit (see A9 in the fix ledger), not a gap to close.

## Who produces what for whom

| Artifact | Producer | Consumers |
|---|---|---|
| census JSON + `memory/inventory/` | Plan 2 | Plans 0, 3, 4, 5, watchdog |
| firing-mode classification (`memory/tests/<skill>.md`) | Plan 2 | Plan 3 (refuses invalid tests), Plan 5 (never modifies state-triggered) |
| validity verdict | Plan 0 | gates Plans 3 and 5 |
| probe results (`.agentify/runs/`, `memory/tests/`) | Plan 3 | Plan 5, watchdog diffs |
| `memory/vocabulary/` | Plan 6 mining (from `transcripts.py`) | Plan 3 tier-1 probes, Plan 4 |
| proposals + decisions | Plan 4 | Plan 4 (never re-propose), Plan 7 docs |
| generated skills/commands | Plan 5 (via `claude/skill.py`) | the user |
| `results.json` | measurement scripts | `check_docs.py`, every `.md` |
| pulse one-liners (watchdog diff, nudges) | `pulse.py` (decision 12) | the user, at session start — and Claude, via hook output in context |

## Appendix A — dependencies (researched July 2026, PyPI metadata verified)

| Capability | Decision | Why |
|---|---|---|
| Secret scan/redact | **`detect-secrets`** (Yelp, 1.5.0) + ~30-line redaction wrapper in `memory/secrets.py` | First-class string API (`scan_line`), ~27 detectors incl. base64/hex entropy; deps only `pyyaml`+`requests`. Hand-rolled credential regexes rot; a false negative here leaks a secret into a file the user may commit. |
| Frontmatter | **`python-frontmatter`** (1.3.0, May 2026) | Round-trip load/dump is exactly the memory store's job; sole dep PyYAML, already in tree. |
| Wikilink lint | hand-roll (~150 lines) | `obsidiantools` drags pandas/numpy/networkx; nothing else is pip-installable and maintained. One regex + fence-masking + set-difference. |
| CLI | **argparse** (stdlib); ~20-line table formatter | typer now hard-depends on rich+shellingham (~6 packages); five flat subcommands don't justify it. click is the upgrade path if ever needed — not typer. |
| JSONL parsing | stdlib `json.loads(line, strict=False)` | orjson has **no lenient mode** for the invalid control characters real transcripts contain — hard disqualifier. |
| Probe subprocess | stdlib `subprocess` (~50 lines) | Popen + line iteration + kill-on-first-event; pexpect/plumbum add nothing for pipe-based stream-json. |
| Probe cache | hand-rolled `cache_dir/<sha256[:16]>.json`, write-temp + `os.rename` | Content-addressed entries are immutable; diskcache's SQLite machinery is unneeded and the project is release-dormant (2023). |

Do **not** depend on `claude-code-log` (verified July 2026: top-level transcript entries use
pydantic default `extra="ignore"`; `attributionSkill` appears nowhere in its models and is dropped
on parse). It is the best-maintained *renderer* of the format; it is not a safe *parser* for us.

## Appendix B — prior art (researched July 2026; feeds Plan 7's comparison table)

| Tool | What it is | Relation |
|---|---|---|
| **`/insights`** (native, shipped) | Local 30-day session analysis → HTML report with friction points and **suggestions for skills/hooks/MCP servers** | The biggest native overlap with Plan 4. The census must list it (Plan 2 A5); the suggester must not duplicate what it already told the user; the docs must name it as the free alternative. |
| **skill-creator** (Anthropic, anthropics/skills) | Authoring pipeline with evals: ~20 trigger queries (should-fire + near-miss should-NOT-fire), with-skill vs baseline runs, and a description-optimization loop on a **60/40 train/held-out split** | Precedent for Plan 5's holdout design — cite it. Its `run_loop.py` needs an `ANTHROPIC_API_KEY`; agentify's OAuth-only probing is a real differentiator. Adopt its near-miss negative-query taxonomy in Plan 3. |
| **crune** (chigichan24, Apache-2.0, TS) | Transcript mining → knowledge graph → SKILL.md synthesis (TF-IDF/SVD/clustering before any LLM call) | Competitor for the *suggest* leg only; no census, no trigger testing, no verification. Name in docs. |
| **claude-insights** (yahav10, MIT, TS) | Scrapes the `/insights` HTML report → generates CLAUDE.md additions and skills | Competitor for the suggest leg; fragile (HTML scraping). Name in docs. |
| **agent-skills-lint**, Vercel `skills lint` | Frontmatter/schema validation (e.g. description 20–500 chars) | Static lint only — no firing test. Their thresholds are a ready-made constraint for Plan 5's generator. |
| **ccusage / sniffly / vibe-log** | Token/cost/usage dashboards | Different axis; no skill analytics. |
| **SkillOpt** (arXiv 2605.23904, verified: "SkillOpt: Executive Strategy for Self-Evolving Agent Skills") | Research: optimizer accepts a skill edit **only on strict held-out improvement** | The plans' citation is legitimate; keep it. |

No shipped tool tests whether an *installed* skill's description actually fires, and none keeps an
audit memory. Anthropic has **not** shipped a skills dashboard as of July 2026 (`skillUsage` is
recorded but unsurfaced; two open feature requests) — the census lane is open but may close; the
trigger test remains the defensible part.

## ⚠ Known ecosystem risk the plans must absorb (July 2026)

**Whether `claude -p` can auto-trigger skills headlessly at all is contested.** anthropics/claude-code
issues #32184 and #36570 report 0% recall for headless auto-triggering (closed as not-planned); yet
S. Spence measured 50–55% baseline activation headlessly using
`claude -p "$Q" --output-format stream-json --verbose --max-turns 1 --allowedTools Skill --permission-mode bypassPermissions`
in sandboxes (Feb 2026), and this repo's own earlier measurements (31–45 s positive probes) imply
probes did fire on this machine. The discrepancy is probably flag/version/auth-dependent.
**Plan 0 therefore opens with Experiment Zero: establish the flag set under which the installed CLI
triggers skills headlessly at all.** If no flag set works, the instrument is dead on arrival and
Plans 3 and 5 are cancelled — that is exactly what the gate is for.

## Testing conventions (Plan 8 applies these)

- Fixtures for transcripts live in `tests/fixtures/corpus/` — small, hand-written JSONL with the
  real record shape (including `attributionSkill` spans and `cwd`), plus one credential-shaped
  string for the secrets tests.
- Anything that talks to the real `claude` binary is marked `@pytest.mark.integration` and skipped
  by default; CI runs unit only. The integration suite is run by hand before a release.
- The bar, restated from Plan 8: *if the implementation were wrong in the way it was actually
  wrong, would this test go red?*

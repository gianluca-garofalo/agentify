# agentify

**Tests whether your Claude Code skills actually fire, and fixes the ones that don't.**

You write a skill. Claude never opens it. The instructions are perfect and completely inert, and nothing tells you.

That's because Claude only reads a skill's **description** at startup, and opens the body if your request matches. If the description doesn't match how you actually talk, the skill is dead — silently, forever.

agentify **tests** whether your skills fire, **diagnoses** the descriptions that don't (and gives you a pre-flight gate so you catch it before you commit), **reads** your history to propose the tools you're missing — and **never lets you believe a skill works without proof.**

```mermaid
graph LR
    A[Read history] --> B[Suggest]
    B --> C[Test]
    C --> D[Fix]
    D --> E[Deliver]
    E --> F[Watch]
    F --> A
```

`Lint`/`Read`/`Suggest`/`Test`/`Fix`/`Watch` are commands you run today (`agentify lint`, `agentify suggest`,
`agentify test`, `agentify fix`, `agentify pulse`). `Fix` performs `Deliver` itself — it only
writes a skill to disk on a clean fire; see below.

## Never ship a dead skill

Two ways to use the gate — both share the same guarantee: nothing is delivered, or believed to
work, untested.

- **Hand-write a skill, then pre-flight it.** `agentify test --new <path-or-name>` before you
  commit. It reads the real `SKILL.md` at that path (frontmatter description + body), probes it
  against your real skill set, and tells you whether it fires cleanly, collides with something
  else, or gets crowded out of the listing.
- **Let agentify write and gate it for you.** `agentify fix <skill-name>` runs the closed loop
  end to end: generate a description from your mined vocabulary, test it in the cohort arm on
  held-out messages, rewrite and retry (bounded), and only write the `SKILL.md` on a clean fire.
  If it still never fires after the retry budget, nothing is shipped — instead `agentify fix`
  prints a `/command` fallback recommendation (a command always fires because you invoke it by
  name) and reports the run's `fallback_rate` and `generate_vs_hint` ratio, so you can see how
  much of the loop was rewriting versus giving up and downgrading to a command. If the fix would
  instead be demoted by the listing budget, it suggests which lower-usage skills to free up via
  `skillOverrides` and records the suggestion in `.agentify/memory/suppressions/`.

Nothing is ever offered — or silently believed to work — untested.

## Comprehensive Plugin Linter

Prevent loading and execution failures before you publish or install your plugins. Running `agentify lint` performs a static structural audit of your Claude Code plugin directory:

- **Manifest Integrity**: Validates `plugin.json` structure, checks type matches on standard fields (like `name`, `version`, and `description`), and parses all configurations.
- **Path Correction**: Verifies that all relative path strings referenced in your manifest or `hooks.json` start with `./` and exist on disk.
- **Directory Layout Auditing**: Detects incorrect nesting warnings (e.g., placing `skills/`, `commands/`, or `agents/` directories inside `.claude-plugin/` by mistake).
- **Executable Permission Gates**: Ensures any referenced executable hook scripts have executable permissions (at least `chmod +x` on Unix/macOS), catching permission-denied errors on startup.

## Specialized Subagents & Plugin Census

Claude Code supports powerful plugin configurations beyond standard skills. agentify is fully equipped to parse, audit, and test these newer, advanced primitives:

- **Subagent Trigger & Constraint Testing**: Just like skills can remain silently inert, custom Subagents (defined in your `agents/` folder as Markdown with frontmatter containing `model`, `effort`, `maxTurns`, and `disallowedTools`) can have failing prompts or constraint violations. When you run `agentify test`, it automatically probes custom Subagents natively in the test sandbox, parses live `stream-json` events for `SubagentStart` and `SubagentStop` patterns, and validates subagent diagnostics (Spawning correctness, Termination turn-limit checks, and disallowed tool constraints).
- **Comprehensive Plugin Census & Token Budgeting**: `agentify status` and `agentify list` act as a complete plugin audit, inspecting Language Server Protocol servers (`.lsp.json` or `lspServers` in `plugin.json`), Background Monitors (`monitors/monitors.json` or `experimental.monitors` in `plugin.json`), Themes (`themes/` or `experimental.themes` in `plugin.json`), and User Configurations (`userConfig` schema blocks) and estimating their startup token cost (derived from character counts).

## Commands vs skills

- **Skills** are invoked by Claude when its description matches your request. They need to fire on their own.
- **Commands** (`/name`) are invoked by you by name. They always fire, but they aren't in the startup listing, so Claude can't remind you.

Different failure modes, different treatment.

## Quick start

### 1. Install and status

```bash
pip install git+https://github.com/gianluca-garofalo/agentify.git
agentify status
```

Says something true immediately, on your existing history, with no hooks and no API key.

### 2. The habit: test before commit

```bash
# Write .claude/skills/ship/SKILL.md, then:
agentify test --new .claude/skills/ship

# Does it fire? Does it collide with your other skills?
```

`--new` takes a **path** to the skill directory (or its `SKILL.md` file directly) and reads the
real frontmatter description + body from disk — a bare name also works once the skill is
discoverable by the census, but a path is what lets you pre-flight a skill before it's wired up
anywhere. Either way it restricts the run to just that skill instead of testing everything. The
pre-flight is the pytest of skills.

Both `agentify test` and `agentify pulse` default to `--scope all` (project + your machine's user
and plugin skills). Pass `--scope project` to restrict either one to this project's
`.claude/skills/` only — useful when auditing a specific project rather than your whole machine.

### 3. Enable the pulse (opt-in)

```bash
agentify enable
```

Writes the hook to **`.claude/settings.local.json`** by default — your personal, uncommitted
settings file, so cloning this repo never hands a teammate without agentify installed a hook
that errors on their machine. Pass `--project` for the committable `.claude/settings.json`
(review what that would add with `agentify status --team` first), or `--user` for
`~/.claude/settings.json` machine-wide.

One line at session start when something changed, silence otherwise. Free, sub-second, never
spends API quota — it only reads directory listings and maintains its own private snapshot
cache under `.agentify/`, never your project files.

## What it remembers

agentify keeps a local markdown memory at `.agentify/memory/` inside your project. Nothing in
agentify edits your `.gitignore` for you — add `.agentify/` yourself if you don't want to commit
it; it's a rebuildable cache, not a source of truth.

All six categories are written by real commands today:

- **Proposals** (`proposals/`): every pattern `agentify suggest` proposed, and whether it was
  accepted, rejected, or turned into a hint — a rejected pattern is never re-proposed.
- **Decisions** (`decisions/`): when `suggest` finds a capability that already exists natively
  and writes a one-line hint to `CLAUDE.md` instead of proposing a new skill, it records why here.
- **Tests** (`tests/`): every `agentify test` (live run) and `agentify fix` verdict — diagnosis,
  collision, accepted/rejected.
- **Vocabulary** (`vocabulary/`): `agentify test` mines your real phrasings from transcripts on
  every run — dry-run included — and writes each unique one with its source session and message.
  Probes are built from this vocabulary, organic openers, or the skill body, never the skill's
  own name or description (the mirror guard).
- **Inventory** (`inventory/`): `status`, `test`, `list`, and `fix` all cache the native CLI
  flags/slash-commands, builtin skills, and installed plugins they found, so `suggest` can dedupe
  against what already exists instead of re-proposing it.
- **Suppressions** (`suppressions/`): when `agentify fix` finds a new or edited skill would be
  demoted by the listing budget, it records the suggested `skillOverrides` suppression — and why
  — here, instead of dropping the recommendation once printed.

It gets better the longer you use `suggest`, `test`, and `fix`, and it never re-proposes what you
rejected.

## Honest limits

- **The census counts. It does not prove any skill helps you.** We don't have that measurement and we don't claim it.
- **The trigger test runs a handful of prompts per skill against your real skill set, with an honest collision matrix — not a large-scale, statistically powered study.**
- **Whether `claude -p` reliably auto-triggers skills headlessly at all, on this install, is still an open question.** The flag-validation experiment meant to answer it (Plan 0's "Experiment Zero") is blocked — there's no validated headless-firing measurement and no `probe-flags.md`/`probe-model.md` verdict on this machine yet, so every probe score agentify reports is an upper bound, not a confirmed firing rate.
- **The cohort scheduler runs about one probe per untested skill (O(skills)), not the leaner O(prompts) design the architecture describes** — it still produces the full per-skill collision matrix, just at a higher probe cost than the ideal.
- **No deploy-and-watch path yet.** Rewrites of an already-dead skill are meant to be validatable by applying with consent and scoring on real usage over time, instead of spending a probe — that path isn't implemented; every rewrite goes back through the probe engine today.
- **No probe checkpoint/resume.** A live `test`/`fix` run that gets interrupted starts over; there's no partial-run resume yet.
- **Not everything is fixable.** Claude Code's own compiled-in skills have no file on disk, so agentify cannot enumerate, count, or fix them — it can only flag a fired skill it can't find anywhere as `fired-but-absent`. Marketplace-clone plugin skills get overwritten on update.
- **Most skill firing is user-initiated.** Any tool claiming to measure "autonomous skill quality" from usage counts alone is measuring typing habits.

## Comparison

| | What it does | Use it instead when |
|---|---|---|
| **`/insights`** (built in, free, local) | Analyses your last 30 days of sessions; suggests skills, hooks, MCP servers <!-- unverifiable: Claude Code cleanupPeriodDays default --> | You want suggestions from your history. **Does not test whether anything fires, dedup against what you rejected, or remember.** |
| **`/doctor`** (built in, free, instant) | Claude Code's own diagnostics | You want a quick health check. |
| **`skillUsage` in `~/.claude.json`** | Claude Code already counts skill invocations | You just want counts. **We read this file — our contribution is the *denominator* (what never fired) and the *fix*.** |
| **skill-creator** (Anthropic) | Authors a skill with trigger evals | You're writing one skill by hand. Needs an `ANTHROPIC_API_KEY`; agentify probes on your existing OAuth login. |
| **crune / claude-insights** | Mine transcripts → generate skills | You want skills generated. They mine by frequency; neither checks whether what it wrote fires. |
| **agent-skills-lint** | Static frontmatter validation | You want format checking. A skill can pass every lint and never fire once. |
| **agentify** | Tests whether skills fire; fixes the ones that don't; proposes what's missing; verifies before delivering; remembers | You want to know that the tooling you have actually works. |

## Coming from 0.2

The 0.2 codebase this replaced was an MCP server that never actually connected (see
[CHANGELOG.md](CHANGELOG.md)). It never shipped to PyPI and is preserved, warts and all, at the
[`v0.2-archive`](https://github.com/gianluca-garofalo/agentify/releases/tag/v0.2-archive) tag. If
you have files left over from it, see [docs/MIGRATION.md](docs/MIGRATION.md).

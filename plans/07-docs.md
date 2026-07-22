> **STATUS: EXECUTED 2026-07-19 — reconciled. Holds — docs realigned twice, `check_docs.py`
> passes.**

# Plan 7 — Documentation

**Depends on Plans 1–6.**

## Why this is a whole plan

This project's founding injury was a documentation injury. `CLAUDE.md` — the one artifact that
always worked, loaded into the model's context every session — announced *"This project defines 9
skills for Claude Code"* while Claude Code loaded **none** of them. That is not drift. It is
load-bearing fiction, and it is why the bug survived for months.

It then happened **five more times, in the planning**: invented numbers in five consecutive drafts,
each one flattering the argument it supported. **Prose vows failed every time.** The enforcement now
lives in [Plan 8, Task 1](08-tests-ci.md) — every number is produced by a script in
[`measurements/`](measurements/) and CI fails if a figure disagrees with the script that claims to
produce it.

**Docs are part of the deliverable, not the write-up.**

## The inventory

Nothing may be skipped silently. If you leave one, say so in your report.

| Artifact | Action | Why |
|---|---|---|
| `README.md` | **Rewrite** | Describes a seven-tool MCP server that no longer exists. |
| `CLAUDE.md` | **Rewrite by hand** | The generator is deleted. Loaded every session. Highest-stakes string in the repo. |
| `CHANGELOG.md` | **New `0.3.0`** | Everything is breaking. |
| `CONTRIBUTING.md` | **Rewrite** | Describes contributing to an MCP server. |
| `pyproject.toml` description | **Rewrite** | *"MCP-native autonomous software engineering framework"* — all four words are wrong. |
| `examples/basic_usage.py` | **Already deleted by Plan 1** (it stops parsing the day the MCP module goes) | Verify it is gone; nothing more. |
| `.claude/` (this repo's) | **Empty it** | 13 inert `.mdc` files. |
| `docs/CLI.md` | **NEW** | `status`, `test`, `suggest`, `memory`, `list`. |
| `docs/MEMORY.md` | **NEW** | What agentify remembers about you, where it lives, how to read it, how to delete it. **A tool that keeps a file about you owes the user this page.** |
| `docs/MIGRATION.md` | **NEW** | For `0.2.0` users: what to delete, and why it was always dead. |
| `plans/` | **Mark executed** — the `STATUS: EXECUTED` banner per the protocol in [plans/README.md](README.md) | A stale plan read as a live instruction is how an agent undoes finished work. |
| Badges | **Prune** | `MCP-Native` is now false. |

## The four things the README must convey

1. **Dead skills are silent.** You write a skill; Claude never opens it; nothing tells you.
2. **The suggester is a decision tree, not a generator.** Often the right answer is *"that already
   exists — here's a hint to use it"*, not a new file. Show the `--worktree` example: it found a real
   need, discovered the native flag, and correctly declined to build a duplicate.
3. **Skills fire from state, not only from words.** So the test unit is a **scenario**, and agentify
   **refuses to touch a skill it cannot validly test.** Say this plainly — it is the safety property.
4. **It remembers.** It gets better the longer you use it, and it never re-proposes what you rejected.

## Task 1 — README

Lead with the problem, in the user's language:

> **agentify makes sure your Claude Code tooling actually works.**
>
> You write a skill. Claude never opens it. The instructions are perfect and completely inert, and
> nothing tells you.
>
> That's because Claude only reads a skill's **description** at startup, and opens the body if your
> request matches. If the description doesn't match how you actually talk, the skill is dead —
> silently, forever.
>
> agentify **tests** whether your skills fire, **fixes** the descriptions that don't, **reads** your
> history to propose the tools you're missing — and **verifies those fire before it hands them to
> you.**

Then:

1. **The loop diagram.** Read → propose → test → fix → deliver → watch. Mermaid.
2. **`Never ship a dead skill.`** State it as the rule. It is the thing that distinguishes this
   from every generator in the space, all of which generate and hope.
3. **Commands vs skills** — you invoke a command by name (so it always fires, and it isn't in the
   startup listing); Claude invokes a skill by matching its description (so it usually *doesn't*
   fire). Different failure modes, different treatment. A reader who misses this misunderstands
   everything else.
4. **Quick start — three beats, in this order.**
   1. Install → `agentify status`: says something true immediately, on existing history, with no
      hooks and no API key. **The install line is
      `pip install git+https://github.com/gianluca-garofalo/agentify.git` until the PyPI name is
      resolved** — the name `agentify` is squatted ([Plan 9](09-ship.md) Task 3); a doc that says
      `pip install agentify` today is promising something that cannot work.
   2. The habit: write a skill → `agentify test --new .claude/skills/ship/` → commit. The
      pre-flight is the pytest of skills; this example is what a skill author remembers.
   3. `agentify enable` — the opt-in pulse, for people who want it watching: one line at session
      start when something changed, silence otherwise.
5. **The honest limits** (Task 4).

**Do not frame this around cost or context budget.** It is not the point, and every earlier attempt
to make it the point produced a number that fell apart on inspection. The value is **correctness**:
you wrote instructions and they are dead.

## Task 2 — `docs/CLI.md`

`status` (census; `--team` for the committable policy view), `test` (trigger test + fix; `--new`
for the pre-flight on an uncommitted skill), `suggest` (intent reading), `list` (what you have —
commands aren't in the startup context, so the model can't remind you), `enable`/`disable` (the
opt-in pulse — what "activating agentify in a project" means), `memory lint`.

Document the pulse's contract prominently: free, sub-second, at most one line, only when
actionable, never repeats itself, never spends or writes. That contract is why enabling it is
safe, and the docs are where the user decides to trust it.

Say which need an API key and which don't. `status` needs nothing — **that the entry point is free
and instant is the adoption story**, and it should be obvious from the docs.

Note: `claude -p` uses the local OAuth token, so `test` works on a developer machine with no API
key — **but not in CI**, where credentials are machine-local and a pipeline would need a real key
and bill real tokens. Say so before someone finds out the hard way.

## Task 3 — Positioning

The honest pitch, and it needs no economics:

> **Most of your skills have never fired. agentify tells you which, and fixes them so they do.**

Comparison table — **including where the alternative wins** (ecosystem re-surveyed July 2026; see
[ARCHITECTURE.md](ARCHITECTURE.md) Appendix B):

| | What it does | Use it instead when |
|---|---|---|
| **`/insights`** (built in, free, local) | Analyses your last 30 days of sessions; suggests skills, hooks, MCP servers, CLAUDE.md additions | You want suggestions from your history. **Name this first — it is the native version of our suggest leg.** What it doesn't do: test whether anything fires, dedup against what you rejected, or remember. |
| **`/doctor`** (built in, free, instant) | Claude Code's own diagnostics | You want a quick health check. |
| **`skillUsage` in `~/.claude.json`** | Claude Code already counts skill invocations (unsurfaced in any UI as of July 2026) | You just want counts. **We read this file rather than reimplementing it** — our contribution is the *denominator* (what never fired) and the *fix*. |
| **`skill-creator`** (Anthropic, anthropics/skills) | Authors a skill, with trigger evals and description optimisation on a held-out split | You're writing one skill by hand. Note: its eval loop needs an `ANTHROPIC_API_KEY`; agentify probes on your existing OAuth login. |
| **[crune](https://github.com/chigichan24/crune)** | Mines transcripts → knowledge graph → SKILL.md | You want skills generated. It mines by **frequency** — it can't tell a habit from a good habit, and it never checks whether what it wrote fires. |
| **[claude-insights](https://github.com/yahav10/claude-insights)** | Scrapes the `/insights` report → CLAUDE.md/skills | Same leg as crune, cheaper; same gap: nothing is verified. |
| **agent-skills-lint / `skills lint`** | Static frontmatter/schema validation | You want format checking. A skill can pass every lint and never fire once. |
| **agentify** | Tests whether skills fire; fixes the ones that don't; proposes what's missing; **verifies before delivering**; remembers | You want to know that the tooling you have actually works. |

**Also be honest that Anthropic is moving here.** `/insights` already ships the suggest leg
natively, `skillUsage` is recorded (unsurfaced — two open feature requests for skill analytics as
of July 2026), and a dashboard could land any release. The *census* and the *suggester* are hooks,
not moats. **The trigger test is the defensible part** — it requires running headless experiments
against your real skill set, which neither a dashboard nor `/insights` will do — and so is the
memory that makes every run build on the last.

## Task 4 — The honest limits

In the README, not buried:

- **The census counts. It does not prove any skill helps you.** We don't have that measurement and
  we don't claim it.
- **The trigger test is 20 prompts, not a proof.** A real experiment with a small n.
- **Not everything is fixable.** ~17 skills are compiled into the Claude Code binary and have no
  file. Marketplace-clone plugin skills get overwritten on update. We can *test* those; we cannot
  *fix* them, and we say so per-skill.
- **Most skill firing is user-initiated.** Any tool claiming to measure "autonomous skill quality"
  from usage counts alone is measuring typing habits.

## Task 5 — `CHANGELOG.md` `0.3.0`

First, a correction the file needs: **it already contains a `0.3.0` entry** (2026-07-11) praising
the pattern miner — code Plan 1 deletes — while `pyproject.toml` says `0.2.0`, and nothing was
ever released. Per [Plan 9](09-ship.md) Task 4, fold that entry into an
`0.2.x (archived, unreleased)` section with one honest line, and let the new `0.3.0` be this:

State what was **broken**, not just what changed:

- the `.mdc` files it generated were **never loaded** — that's Cursor's format
- the `.claude/mcp.json` it wrote was **never read** — Claude Code reads `.mcp.json` at the repo
  root, so the MCP server never connected
- the "pattern miner" was substring matching
- `verify` returned a **false green** when unconfigured

Users deserve to learn this from us.

## Task 6 — `docs/MIGRATION.md`

For a `0.2.0` user: `.agentify/history/*.json` (archive — no current feature uses it), `.claude/*.mdc`
(dead, delete), and any hand-written `.mcp.json` pointing at `agentify serve` — **that command no
longer exists**, and a stale entry is a startup error every session, so removing it is required.

---

## Acceptance criteria

- [x] Every inventory row handled, or reported as skipped.
- [x] Every capability claim traces to code that does it.
- [x] `Never ship a dead skill` is stated as the rule.
- [x] Commands vs skills is in the first screen.
- [x] `/doctor` and `skillUsage` — the free, installed alternatives — are named and answered.
- [x] **No token or dollar figure appears anywhere.** Not the framing, not a footnote.
- [x] **No number appears that has not been measured.** Not in output, not in docs, not in a
      motivating example. (An earlier README's opening line claimed a workflow happened "eleven
      times." It happened once.)
- [x] The limits — builtins unfixable, marketplace skills overwritten, census is correlational —
      are in the README.
- [x] `CLAUDE.md` claims only what exists on disk.
- [x] `CHANGELOG` says what was broken.
- [x] `examples/basic_usage.py` runs or is gone.

## The test

Give the README and the source to someone who has seen neither. Ask: **"What does this do, and what
is it bad at?"**

Both answerable from the README alone, or it isn't done.

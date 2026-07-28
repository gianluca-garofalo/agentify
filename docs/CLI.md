# CLI Reference

## Global flags

| Flag | Default | Description |
|---|---|---|
| `--project-dir PATH` | cwd | Project directory |
| `--corpus PATH` | `~/.claude/projects` | Transcript root override (for CI and tests) |
| `-v` / `--verbose` | | Debug logging |

## `agentify status [--json] [--team]`

Census: inventory your skills, agents, plugins, and usage. Free and instant — no API key, no
`claude` invocation beyond a local `claude --help` flag probe.

Text output has two sections:

- **THIS PROJECT** — skills defined in this repo's `.claude/skills/`.
- **YOUR MACHINE** — everything machine-global: your user-level skills (`~/.claude/skills/`),
  plugin-provided skills, and any `fired-but-absent` entries (skills a transcript attributes a
  fire to, but that no longer exist anywhere on disk — removed, or one of Claude Code's own
  compiled-in skills, which have no file surface and can't be enumerated).

Each row shows `SKILL`, `SOURCE`, `FIRED` (count from deduplicated transcript attributions —
never a probe), `LISTING` (`full` or `truncated`, from the listing-budget ranking — `name-only`
is a defined value for a finer-grained budget mode not yet produced, since today's budget mode
is the binary `fits`/`priority`), and `FIXABLE BY` (`rewrite` for project/user skills, `override`
for anything you can suppress via `skillOverrides`). Below the tables: a coverage line (transcript date range and session count), a
"Healthy: N/M skills have fired at least once" line, and a listing-budget summary (chars used vs.
budget, and the mode: `fits` / `priority` — `priority` means at least one skill was demoted and
ranked by the usage-decay score; per-skill `LISTING` then reads `truncated` for a demoted
skill).

When relevant Claude Code plugin components are discovered on the host machine, the status output includes additional audited sections:
- **LSP SERVERS**: Shows any registered Language Server Protocol configurations and lists their estimated LLM startup token cost (estimated as roughly one token per four characters of serialized JSON configuration length).
- **BACKGROUND MONITORS**: Shows registered monitors (`monitors/monitors.json` or `experimental.monitors` in `plugin.json`) and lists their estimated token cost.
- **THEMES**: Shows themes configured inline or located under the `themes/` subfolder.
- **USER CONFIGURATION SCHEMAS**: Lists `userConfig` declarations (which define configurations prompted during plugin setup) alongside their estimated token cost.

- `--json`: machine-readable output, schema `agentify.census/1` (stable; extended, not broken,
  across releases)
- `--team`: adds a `TEAM POLICY` section — the committable `skillOverrides` a teammate cloning
  this repo's `.claude/settings.json` would get, so you can review it before committing

## `agentify test [SKILL…] [--new PATH] [--all] [--dry-run] [--max-runs N] [--budget-minutes N] [--scope {all,project}] [--json]`

Trigger test: probe whether skills actually fire (and whether specialized Subagents trigger, terminate on time, and obey tool constraints).

- **Subagents Testing**: `agentify test` automatically detects specialized subagents in your plugin/project (defined under the `agents/` directory as Markdown files with YAML frontmatter containing constraints like `maxTurns` and `disallowedTools`).
  - During a live probe run, if testing a subagent, `agentify test` triggers the subagent natively in the sandboxed project.
  - It intercepts stream-json stdout and checks for `SubagentStart` and `SubagentStop` patterns.
  - It evaluates and logs **Subagent Diagnostics** under `subagent_diagnostics` in the JSON/test output:
    - `spawned`: whether the subagent started natively when triggered.
    - `terminated_on_time`: whether the subagent terminated cleanly and respected the `maxTurns` limit.
    - `stayed_within_constraints`: whether the subagent adhered to its `disallowedTools` configuration (reporting any disallowed tools called).

- With no `SKILL…` and no `--new`, every discovered skill is tested (`--all` is accepted
  explicitly for clarity/scripting, but it is currently equivalent to the default — there is no
  behavior today where omitting `--all` restricts the set on its own).
- `SKILL…`: test only these skills by name.
- `--new PATH`: pre-flight a single skill — restricts the run to just that skill (plus any others
  named on the command line). This is the "test before commit" habit: write
  `.claude/skills/<name>/SKILL.md`, then `agentify test --new .claude/skills/<name>` (a path to
  the skill directory, or straight to its `SKILL.md`). It **reads that file's real frontmatter
  description and body from disk** and uses them as the probe target, so it works even for a
  skill that isn't wired up anywhere else yet. A bare name is also accepted and resolved against
  the census (falling back to an empty placeholder — which always reports as broken — only if
  neither a path nor a known skill name matches). If in doubt, skip `--new` — running
  `agentify test` with no arguments already tests every skill, including a brand-new one.
- `--max-runs N` / `--budget-minutes N`: hard caps on live probes; anything dropped is reported
  by name, never silently discarded.
- `--scope {all,project}`: default `all` (project + user + plugin skills, unchanged). `project`
  restricts the run to this project's `.claude/skills/`, excluding the host machine's
  `~/.claude/skills` (user) and plugin skills — useful when auditing a specific project rather
  than your whole machine.
- `--json`: machine-readable output.

**Every run mines vocabulary first, silently.** Before anything else, `agentify test` extracts
your real message phrasings from the transcript corpus and writes new ones to
`.agentify/memory/vocabulary/` (with source session + message provenance) — this happens even in
`--dry-run` and never invokes `claude`. Probe prompts are then built from that vocabulary, from
organic openers, or from the skill's own body — **never from the skill's name or description**
(the mirror guard: a probe can't reuse the same text it's supposed to be testing). The tier that
produced each probe (`1` vocabulary, `2` organic, `3` body, `4` generic fallback) is recorded with
the result.

**Passive-first, always.** Before anything is probed, each skill is classified `state` (fires
from context/tool output, not a prompt — never validly testable by a probe and always skipped),
already `passive_answered` (it has a real organic fire in your transcripts, so the corpus
outranks the sandbox and no probe is spent on it), or genuinely untested (goes in the probe pool).

- `--dry-run`: classifies everything above and reports the plan — `would_probe` vs.
  `passive_answered` vs. `state_skipped`, an estimated wall-clock (skills left to probe times a
  fixed 40s-per-probe estimate), and an upper-bound caveat. **`claude` is never invoked in a
  dry run.**
- **Live run** (no `--dry-run`): runs a clean control-arm probe first (asserted to fire nothing —
  if it does, the sandbox is leaking and every score in the run is flagged unreliable), then
  drives real probes in a cohort-primary schedule (probe order randomized), and prints the
  **collision matrix** — for every skill probed, which skill(s) actually fired in that turn, so
  you can see competition between your own skills, not just a pass/fail. Each result carries a
  diagnosis: `working`, `broken description` (rewrite it), `demoted by listing budget` (free
  space with `skillOverrides`), or `out-competed` (narrow the competing skill). Every verdict is
  written to `.agentify/memory/tests/`. The schedule spends roughly one cohort probe per
  untested skill (`O(skills)`) — it does not yet pack multiple skills' worth of signal into fewer
  prompts, so the collision matrix costs more quota than the leaner `O(prompts)` design would.
  Also populates `.agentify/memory/inventory/` with the native flags/builtins/plugins the run
  discovered, alongside the vocabulary mining above.

**Note:** `claude -p` uses your local OAuth token, so `test` works on a developer machine with no
API key — **but not in CI**, where credentials are machine-local; a pipeline would need a real
API key and would bill real tokens for every probe.

**Known gap:** if the `claude` binary is missing or fails during a *live* run, today every probe
just reports "didn't fire," which reads identically to a genuinely broken description — there is
no distinct "claude unavailable" diagnosis for `test` yet (unlike `suggest`, which does detect
this). If a live run reports everything as broken, check that `claude` runs and you're logged in
before trusting the diagnosis.

## `agentify fix <skill> [--max-retries N] [--json]`

The closed loop, wired to a command: generate → test → rewrite → deliver, bounded, and it never
ships a dead skill.

- Builds evidence from `.agentify/memory/vocabulary/` for `<skill>` (falling back to your raw
  transcript openers if none are mined yet), splits it into a fit set and a held-out test set,
  and generates a description from the fit set via `claude` (`AGENTIFY_CLAUDE_BIN` overrides the
  binary, same as `test`).
- Tests the generated skill in the **cohort arm** — against your real skill set, with real
  `skillUsage` seeded — on the **held-out** messages the generator never saw. A skill is only
  delivered (its `SKILL.md` written to `.claude/skills/<name>/`) on a clean fire against every
  held-out message; anything less and nothing is written.
- On failure, rewrites the description using more of the fit-set vocabulary and retries, up to
  `--max-retries` (default 3).
- If it still never fires: prints a **`/command` fallback recommendation** — naming the exact
  downgrade (`/skill-name`) and why a command always fires where a skill might not — instead of
  delivering something untested.
- If the failure is a listing-budget demotion instead of a bad description: suggests which
  lower-usage existing skills to suppress via `skillOverrides`, and writes that suggestion to
  `.agentify/memory/suppressions/` (with reason and provenance) rather than only printing it.
- Reports `fallback_rate` (fraction of the run's attempts that ended in a `/command` fallback)
  and `generate_vs_hint` (generate-call count vs. rewrite/hint-attempt count) so repeated runs
  show whether the loop is mostly generating cleanly or mostly grinding through rewrites.
- Refuses outright, without touching anything, in two cases: the skill is `firing_mode: state`
  (state-triggered skills were never validly testable by a prompt probe and are never modified),
  or there's no held-out evidence at all to test against.
- `--json`: machine-readable output (the same fields the human summary is built from).

**Note:** same OAuth-only, developer-machine constraint as `test` — `agentify fix` calls
`claude -p` and does not work unattended in CI.

## `agentify suggest [--json]`

Decision tree: read your history and propose skills, hints, or nothing. Needs `claude` on PATH
and a logged-in session (uses `claude -p`, same as `test`).

- If `claude` is missing or the call fails, `suggest` exits **1** and prints
  `Analysis unavailable -- claude binary not found/failed: <reason>` — it never fakes a
  zero-candidate success.
- For a proposal in the "hint" branch (something that already exists natively), `suggest` prints
  the proposed one-line hint and asks for confirmation before writing it to `CLAUDE.md`'s managed
  hints block; nothing is written non-interactively or in `--json` mode without that consent.
- A pattern that was previously rejected or superseded is never re-proposed.
- `--json`: machine-readable output.

Explicit invocation only. The pulse (`agentify pulse`) may nudge you to run it; it never runs it
for you.

## `agentify memory` / `agentify memory lint [--fix]`

`agentify memory` (no subcommand) ensures the memory directories exist, rebuilds the index, and
prints an entry count.

`agentify memory lint` checks integrity: orphaned entries missing from the index, index entries
pointing at missing files, broken `[[wikilinks]]`, missing provenance (`sources`) on proposal and
vocabulary entries, duplicate content, stale references to skills that no longer exist, and
contradictory accepted/rejected verdicts on the same subject.

- `--fix`: rebuilds the index and clears orphan/missing-index errors. It never resolves a
  contradiction for you — that needs a human decision.
- Exit code 2 if any lint errors remain.

## `agentify list`

Lists every skill and command the census found, and how you'd invoke each one — `/name` for
project/user/plugin skills, or `(model-invoked only)` for entries with no invocable source (e.g.
a `fired-but-absent` skill). Commands aren't shown in the model's own startup context, so this is
how you rediscover them.

## `agentify lint [--plugin PATH]`

Static plugin manifest and directory layout linter. Highly recommended to catch configuration errors before delivery or publication.

It performs several structural and format checks on the target directory (defaults to current directory if not supplied):
- **Locates Manifest**: Searches for `plugin.json` or `.claude-plugin/plugin.json` under the target directory.
- **Validates JSON & Types**: Ensures valid JSON syntax and type correctness on standard fields (`name`, `version`, and `description` must be strings).
- **Checks Relative Paths**: Scans all values in `plugin.json` and `hooks.json` to verify that any relative path starts with `./` and exists on disk.
- **Directory Structure Nesting**: Detects and warns about incorrect nesting (e.g. placing `skills/`, `commands/`, or `agents/` folders incorrectly inside `.claude-plugin/` rather than at the plugin root).
- **Executable Script Permissions**: Inspects Unix/macOS file permissions on any referenced executable hook script (such as `./hooks/my-script.sh`) to ensure they are set to executable (`chmod +x`), preventing startup failure.

If any lint errors or structural warnings are found, it outputs the details and exits with exit code **3** (or prints `Plugin is clean` and exits with `0` on success).

## `agentify enable [--local] [--project] [--user]`

Install the SessionStart pulse hook.

- **Default (no flag): `--local`.** Writes to the **non-committable**
  `.claude/settings.local.json` in the project — ARCH decision 12: a hook committed into the
  project's shared `.claude/settings.json` would run `agentify pulse` on every teammate's
  machine, and error every session for anyone who hasn't installed agentify. Local scope is the
  only default that can't do that.
- `--project`: writes to the **committable** `.claude/settings.json` instead — use this only if
  the whole team has (or will have) agentify installed. Check what it would add first with
  `agentify status --team`.
- `--user`: machine-wide, `~/.claude/settings.json`.

The pulse is free, sub-second, at most one line, only when actionable, and never repeats the same
finding twice. Installing/removing never touches unrelated keys already in the settings file, and
running `enable` twice (or `disable` on an already-clean file) is a no-op that says so.

## `agentify disable [--local] [--project] [--user]`

Remove the pulse hook, same scope rules as `enable`.

## `agentify pulse [--scope {all,project}]`

Internal — run by the SessionStart hook, not meant to be typed by hand. Diffs the current skill
inventory against its last snapshot (`.agentify/inventory_snapshot.json`) and, only when skills
were added since last time, prints one line: `New skills detected: ..., Run agentify test to
check for collisions.` Never spends API quota (no `claude` invocation) and never touches anything
outside its own snapshot cache.

- `--scope {all,project}`: default `all` (project + user + plugin skills, unchanged). `project`
  restricts the inventory diff to this project's `.claude/skills/`, excluding the host machine's
  `~/.claude/skills` (user) and plugin skills.

## Exit codes

| Code | Meaning |
|---|---|
| 0 | Success |
| 1 | Operational error — currently enforced for `suggest` (`claude` missing or failing) |
| 2 | Gate failure (`memory lint` found rot; the separate `plans/measurements/check_docs.py` script uses this for a stale/uncited number in docs) |
| 3 | Plugin lint failure (`agentify lint` found manifest validation, directory nesting, relative path existence, or hook execution permission errors) |

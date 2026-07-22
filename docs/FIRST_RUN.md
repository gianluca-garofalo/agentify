# Running agentify on a real project

A staged, quota-conscious walkthrough. **Everything in Steps 1–3 is free and offline** (no model
calls, no quota). **Step 4 onward spends your OAuth quota** — that's where you actually validate
whether skills fire. Do the free steps first, then probe *one* skill before scaling.

> Why staged: a live probe runs `claude -p` and takes roughly 30–45 s each, on your rate-limit
> quota (not your wallet). And there's an open question — see Step 4 — about whether headless
> firing works on your install at all. So: look before you leap.

---

## 0. Make `agentify` runnable

The console script lives in this repo's venv. Pick one:

```bash
# Option A — full path (works immediately, no setup)
AGENTIFY=/Users/c.istrate/brownfield-sandbox/agentify/.venv/bin/agentify
$AGENTIFY --help

# Option B — put it on your PATH for the session
export PATH="/Users/c.istrate/brownfield-sandbox/agentify/.venv/bin:$PATH"
agentify --help

# Option C — install it as a standalone tool (global, survives shells)
uv tool install --editable /Users/c.istrate/brownfield-sandbox/agentify
agentify --help
```

The examples below assume `agentify` is on your PATH (Option B or C).

**Invocation rule:** global flags (`--project-dir`, `--corpus`) go **before** the subcommand;
per-command flags (`--json`, `--dry-run`, `--scope`, `--team`, …) go after:

```bash
agentify --project-dir ~/code/myapp status --team      # correct
agentify status --project-dir ~/code/myapp             # WRONG (errors)
```

Defaults: `--project-dir` = current dir, `--corpus` = `~/.claude/projects`. So the simplest usage is
just to `cd` into the project:

```bash
cd ~/code/myapp
agentify status
```

---

## 1. Census — what have you got, and what looks dead? (free, offline)

```bash
cd ~/code/myapp
agentify status            # THIS PROJECT vs YOUR MACHINE, per-skill FIRED count + FIXABLE BY
agentify status --team     # + the committable skillOverrides policy view
agentify status --json     # machine-readable (schema agentify.census/1)
agentify list              # every skill + command and how to invoke it
```

Read the `FIRED` column: a skill with `0` that you'd *expect* to have fired is a dead-skill
candidate. `status` is 100% offline — it only reads your `~/.claude` config and transcripts, plus a
`claude --help` for the native-flag list.

> Heads-up: the **YOUR MACHINE** section intentionally includes your *global* `~/.claude/skills`.
> If you want a run scoped strictly to this project, use `--scope project` on `test`/`pulse`.

---

## 2. Suggest — what are you missing? (one cheap model call)

```bash
agentify suggest           # reads your history, runs the generate/hint/test/nothing decision tree
agentify suggest --json
```

This makes **one** `claude -p` call (not a probe storm) to analyze your openers. If `claude` isn't
reachable it exits 1 and says so — it never fakes a result. Offline, it still reports how many
openers it found.

---

## 3. Dry-run the trigger test — see the plan without spending anything (free)

```bash
agentify test --dry-run                 # what it WOULD probe vs what your transcripts already answer
agentify --project-dir . test --dry-run --scope project   # this project's own skills only
```

`--dry-run` never launches `claude`. It shows three buckets: **answered by transcripts already**
(skipped — passive first), **would probe**, and **state-triggered skills skipped for safety** (a
lint-gate that fires on edits must never be one-shot probed). Look at "would probe" and decide what's
worth spending quota on.

---

## 4. The real validation — probe ONE skill (spends quota) ⚠️

This is the moment of truth (Plan 0's "Experiment Zero"): does `claude -p` actually trigger skills
headlessly *on your install*? Start with a single skill and a hard cap:

```bash
# probe a single named skill
agentify test <skill-name>

# or cap a scoped run to one probe
agentify --project-dir . test --scope project --max-runs 1
# you can also bound by time:  test --budget-minutes 5
```

Each probe is ~30–45 s. **Interpreting the result:**
- It reports which skill fired, a collision matrix, and a diagnosis (`working` /
  `broken description` / `out-competed` / `demoted by listing budget`).
- If a skill you *know* is fine comes back `broken description` — and especially if **everything**
  does — that's the known caveat: headless firing may not work on your install, and every score is
  an **upper bound**, not gospel. Do **not** mass-rewrite on that basis.
- If a genuinely dead skill fires under a phrasing from your own history, the instrument works and
  the diagnosis is trustworthy.

Every outcome is written to `.agentify/memory/tests/` in the project.

---

## 5. Fix a dead skill, end to end (spends quota, optional) ⚠️

```bash
agentify fix <skill-name>                 # generate -> test on held-out phrasings -> deliver or fall back
agentify fix <skill-name> --json
agentify fix <skill-name> --max-retries 1 # fewer rewrite attempts = less quota
```

It only writes a new `SKILL.md` if the rewrite **actually fires** on held-out messages the generator
never saw. If it never fires, it delivers nothing and recommends a `/command` fallback (a command is
invoked by name, so it always fires). Nothing dead ever ships.

---

## 6. Opt-in watcher (free)

```bash
agentify enable      # installs a SessionStart hook in .claude/settings.local.json (NOT committed)
agentify pulse       # what the hook runs: silent unless a skill was added/changed; never spends quota
agentify disable     # removes the hook cleanly

agentify enable --project   # if you WANT it committed for the whole team (.claude/settings.json)
```

---

## 7. Inspect what it learned (free)

```bash
agentify memory            # entry count + rebuilds the index
agentify memory lint       # validates the memory store (orphans, broken links, contradictions, provenance)
```

Memory lives in `.agentify/memory/` (proposals, decisions, tests, vocabulary, inventory,
suppressions) — plain markdown you can read.

---

## Quota discipline (the one rule that matters)

`status` / `list` / `memory` / `pulse` / `enable` / `--dry-run` = **free**.
`suggest` = one cheap call. `test` / `fix` = **real probes on your quota** — always `--dry-run`
first, always cap (`--max-runs` / `--budget-minutes`), probe one skill before a batch.

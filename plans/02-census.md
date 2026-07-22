> **STATUS: EXECUTED 2026-07-19 — reconciled after rework. Settings precedence fixed
> (managed > local > project > user), span-dedup wired, the firing-mode classifier fails safe on
> ambiguous timestamps, listing-status/budget-decay wired, the invocation split (user/model/
> unclassifiable) is populated, native-flag parsing cleaned up, `fired-but-absent` emitted. One
> honest limitation remains open — see the unticked box below.**

# Plan 2 — Census

**Depends on Plan 1.** Read-only. No hooks, nothing to install.

The census is the **substrate**, not the product. Its headline claim in an earlier draft — *"most
of your skills have never fired"* — is **false on the machine these plans were written on.** With
the corrected enumeration below: **7 file-backed skills, 5 have fired, 2 have not.** That is not a
shocking diagnosis; it is "you wrote two skills for a side project."

The census exists to feed [Plan 3](03-trigger-test.md) and [Plan 4](04-suggest.md). It is a
hook, and a modest one. **Do not build the pitch on it.**

Honest estimate: **2.5–3 weeks.** Enumeration is why.

---

## Part A — Enumeration: six sources, and every one has a trap

### A1. Project and user skills

`<repo>/.claude/skills/*/SKILL.md`, `~/.claude/skills/*/SKILL.md`. Writable.

### A2. Plugin skills — **do not glob**

An earlier draft ran `find ~/.claude/plugins -name SKILL.md`, got 30, and built the entire pitch on
it. **29 were an un-installed marketplace catalog** — a downloaded list of plugins you *could*
install. `settings.json` said:

```json
"enabledPlugins": { "claude-devkit@claude-devkit": true }
```

**One plugin was enabled.**

Correct enumeration:

1. `settings.json` → `enabledPlugins`
2. join to `~/.claude/plugins/known_marketplaces.json` → `installLocation`
3. glob under it, handling **two layouts**:
   - `<loc>/skills/*/SKILL.md` — *directory* source (may point **outside `~/.claude` entirely**,
     e.g. at a repo the user owns)
   - `<loc>/plugins/*/skills/*/SKILL.md` — *github* source

**Do not trust `~/.claude/plugins/cache/`** — verified stale (1 of 4 skills for an enabled plugin).

**Which `settings.json`?** There are up to four — `~/.claude/settings.json`,
`<repo>/.claude/settings.json`, `<repo>/.claude/settings.local.json`, and managed policy. All exist
on real machines. `extraKnownMarketplaces` can live in any of them. The precedence is pinned in
[ARCHITECTURE.md](ARCHITECTURE.md) (decision 9: managed > local > project > user, mirroring the
CLI's own documented precedence); if the installed CLI demonstrably differs, follow the CLI and
fix the decision entry.

### A3. Plugin **agents, commands, and hooks** — the biggest gap

Marketplace plugins ship `agents/` and `commands/` directories, not just `skills/`. An earlier draft
enumerated only project/user `.claude/agents/*.md`.

**`attributionAgent` has 1,099 occurrences on this machine — more than `attributionSkill` (852).**
Agents are the *larger* attribution channel and were being ignored.

**And plugin hooks are entirely unenumerated.** `claude-devkit` ships four, including a
`SessionStart` hook that **injects a coding-standards document into every real session.** That is
invisible to the census and it directly confounds [Plan 3](03-trigger-test.md)'s sandbox, which has
no hooks at all.

Enumerate all three. Report the hooks especially — a hook that fires every session is a behaviour
modifier the user has probably forgotten about.

### A4. Builtin skills — **there is no file**

Roughly a dozen-plus skills are **compiled into the Claude Code binary** (`code-review`,
`deep-research`, `dataviz`, `verify`, `run`, `init`, …). They exist on the filesystem nowhere.

**Do not state a count you have not measured.** An earlier draft said "roughly seventeen" — that was
a guess with a decimal point. **Count them, or say "an unknown number."**

You can learn their names from attribution. You cannot read their descriptions.

**But you *can* control them** — see A6.

### A5. Claude Code's own built-in flags and slash commands — **this is not optional**

[Plan 4](04-suggest.md)'s rule is *"do not propose what already exists."* That rule is
**unenforceable** unless the census knows what Claude Code itself ships.

Concretely: a reviewer ran Plan 4 and it proposed `/worktree` — and **Claude Code already has
`-w, --worktree`.** (The proposal survived only because the model spotted a genuine gap the native
flag doesn't cover.) Without this enumeration, the tool will keep proposing things the CLI already
does.

Parse `claude --help`. Enumerate the built-in slash commands. Put them in the census.

**Include `/insights`.** As of mid-2026 Claude Code ships a native, local, free session-analysis
report that *already suggests skills, hooks, and MCP servers* — it is the single largest native
overlap with [Plan 4](04-suggest.md), and a suggester that doesn't know it exists will duplicate
it. (It is also a data source: the community tool `claude-insights` mines its HTML report instead
of raw transcripts.)

### A6. `skillOverrides` — **suppression, not repair**

The binary carries a native per-skill settings key — a **4-value enum**:

```
skillOverrides:  record(string, enum(["on", "name-only", "user-invocable-only", "off"]))
```

**It works on everything — including builtins and marketplace clones.** No files touched, nothing
clobbered on plugin update.

**But there is no field for a replacement description.** So for a broken builtin you can *suppress*
it — you **cannot repair** it. An earlier draft's claim that this "solves the write path" was wrong;
it **routes around** it. Report it honestly per skill.

**`user-invocable-only` is the valuable one:** it is `disable-model-invocation` applied *externally to
any skill*, from a **committable project `.claude/settings.json`** — i.e. a **team-wide skill policy
in git, code-reviewed.** Reviewers called this the best product idea in the set. Nobody is using it.

Enumerate the current overrides, report them, and **write the inventory to `memory/inventory/`.**

---

## Part B — Usage: `skillUsage` exists, and **its keys collide**

`~/.claude.json` contains:

```json
"skillUsage": {
    "claude-devkit:commit": { "usageCount": 9, "lastUsedAt": "..." },
    "commit":               { "usageCount": 7 },     ← SAME SKILL, second key
    "check":                { "usageCount": 1 }      ← TWO project skills named `check`
}                                                       in two different repos share this counter
```

An earlier draft's acceptance criterion said *"read `skillUsage`, do not recompute."* **That is
wrong in two ways:**

1. **Bare and namespaced keys coexist for the same skill.** Read it naively and you report `commit`
   **twice, as two skills, with two different counts** — and the never-fired denominator, which is
   the census's whole contribution, is wrong.
2. **It is a flat, global, unqualified name map.** Two project skills named `check`, in two
   different repos, share one counter. **Project skills — the population agentify exists to fix —
   are exactly the ones `skillUsage` cannot attribute.**

**So: merge the keys, and cross-check against the transcripts (which carry `cwd`, so they *can*
attribute per-repo).** `skillUsage` is a useful cross-check, not a replacement.

The merge rule is pinned in [ARCHITECTURE.md](ARCHITECTURE.md) (decision 2): a bare key merges
into a namespaced key only when exactly one enabled skill's tail name matches — sum `usageCount`,
take max `lastUsedAt`, drop the bare key; zero or multiple candidates ⇒ keep the bare key, mark it
`ambiguous`, and let the transcript cross-check attribute it. Implement that rule, not a
paraphrase of it.

## Part C — The transcripts

`~/.claude/projects/<sanitized-cwd>/<session-uuid>.jsonl`.

**The corpus has a TTL.** `cleanupPeriodDays` (default **30**) deletes session files at every
Claude Code startup — verified against the settings docs and observed live (oldest transcript on
the dev machine: 27 days). Consequences:

- **Every count is a windowed count.** The census must print its coverage window — *"history
  covers 2026-06-17 → 2026-07-14, 92 sessions"* — or "fired 0 times" reads as *never* when it
  means *not in the last month*. Put the window in the `--json` output too.
- On a brand-new install, agentify sees at most the last 30 days of an existing project — say so
  in the docs rather than letting the user assume lifetime coverage.
- `agentify enable` should **offer** (consent-gated, like everything) raising
  `cleanupPeriodDays` in the user's settings, so the corpus grows from that day on.
- This is why [Plan 6](06-memory.md)'s memory matters more than it looks: transcripts expire;
  `vocabulary/` and `tests/` are the only place the knowledge survives the TTL.

**Never reconstruct the sanitized directory name.** It is lossy — `foo_bar` and `foo-bar` collide.
Glob everything and read the **`cwd` field inside each record.**

**Write the parser** (~80 lines). Do **not** depend on `claude-code-log`: its pydantic models use
`extra="ignore"` and **silently drop `attributionSkill`**.

**Attribution is a span tag, not an action credit** — 8 invocations produced 252 attributed records.
**Deduplicate by span** or your counts are wildly inflated.

**Exclude agentify's own sessions.** The transcripts now contain this project's own analysis runs —
a reviewer found their own task prompt sitting in the corpus. Filter by `cwd`. Without this, every
run pollutes the corpus the next run reads.

## Part D — Firing-mode classification (**the safety guardrail — do not skip**)

For every skill, from the transcripts, compute the **gap** between the user's message and the skill
firing, and classify:

| Mode | Signal | Consequence |
|---|---|---|
| **prompt-triggered** | fires within ≤3 tool-calls of a user message | Testable with a one-shot probe. |
| **state-triggered** | fires a long way after — median across this machine is **~17 tool-calls** | **NOT testable with a one-shot probe.** `check` fires because Claude *finished editing*, not because anyone asked for linting. |
| **never fired** | no fires at all | No history to classify from. Classify from the skill's own description/body instead: *"run after making changes"* is state-triggered by design. |
| **user-invoked** | the preceding message *named* the skill | Tests obedience, not triggering. Useless as ground truth. |

**Why this is load-bearing:** without it, [Plan 3](03-trigger-test.md) probes `check` with a one-shot
prompt, scores it **0/20**, and offers to **rewrite a skill that works perfectly.** That is the one way
this tool can actively harm a user, and this classifier is the entire defence.

Write the classification to `memory/tests/<skill>.md`, and the *reason* to `memory/decisions/` — so
the next run doesn't re-derive it, or forget it.

## Part E — States the naive design misses

**`fired-but-absent`** — a skill in old transcripts that exists nowhere now (`kpi-report`: ~105
attributed records, no file, not in the binary). A **state**, not a crash.

**`capped` / `demoted`** — computed deterministically, **no LLM call at all.** The budget truncates
descriptions to fit and, when that isn't enough, demotes them to **name-only**, ranked by
recency-decayed usage. Decompiled from the binary — **implement this, don't paraphrase it:**

```js
score(s) = usageCount × max(0.5 ** (daysSinceLastUse / 7), 0.1)   // 0 if never used
// sort desc; greedily keep full descriptions while budget remains; the rest → name-only.
// budgetMode ∈ {"fits","truncate","priority","names-only"}.  BUILTINS ARE EXEMPT.
```

Two consequences: **`usageCount: 0 ⇒ score 0 ⇒ bottom, unconditionally** — a brand-new skill is
*pinned* at the bottom, and being demoted is what stops it firing. And **the pressure falls entirely
on the user's own and plugin skills**, because builtins are exempt.

*(An earlier draft claimed the budget only truncates and never drops. That was wrong, it was written
into a table labelled "Verified", and it was based on a grep that found the settings-doc string and
stopped. Hence Rule 2: **a failed grep is not a verification.**)*

**`user-invoked` vs `model-invoked`** — **harder than it looks:**

> **Claude Code expands a slash command into the skill body before it reaches the transcript.**
> There is no literal `/commit` in the record — there is the *contents of the commit skill*.

Grepping for `/<name>` returns essentially nothing. Instead: match the expanded body against known
skill bodies; **also catch prose invocation** (*"use our /commit skill"*, *"apply the commit skill in
there"*), which is common and is **not** a literal slash command. Intent is often set turns earlier
(*"yes"*, *"ok go ahead"*), so look across the session.

**Report what you could not classify**, and **do not bias**. An earlier draft said *"when in doubt,
classify as user-invoked"* — which rigs the result toward the conclusion the plan wanted.

---

## Output

Machine consumers get `agentify status --json` — the schema is `agentify.census/1`, pinned in
[ARCHITECTURE.md](ARCHITECTURE.md). Humans get the table below, under three requirements:

1. **Separate THIS PROJECT from YOUR MACHINE.** Most of the census (user skills, plugins,
   builtins) is machine-global and identical in every repo; project skills are the part that
   changes. A user who runs `status` in two repos must not conclude the tool is broken because
   the output barely differs. Two sections, project first.
2. **The healthy screen must be worth reading.** On a machine where most skills fire, the honest
   output is undramatic — make it *satisfying*, not empty: what was checked, what is provably
   healthy and how that's known (`passive`, n fires), what hasn't been verified since when. A
   tool whose happy path feels like "nothing to see" gets uninstalled.
3. **`status --team`** renders the repo's committable policy view: what a teammate cloning this
   repo gets — project skills, `.claude/settings.json` `skillOverrides`, and what *their* model
   would see in the listing as a result. This is the `skillOverrides`-as-code-reviewed-policy
   idea (A6) made actionable instead of merely reported. (v1: same census data, filtered to
   committable sources; no probing.)

**[Illustrative shape only. Do not port these values.]**

```
$ agentify status

SKILLS                SOURCE           FIRED  LISTING     FIXABLE BY
commit                plugin(owned)       9   ok          rewrite | override
check                 project             1   ok          rewrite | override
add-asset             project             0   ok          rewrite | override
code-review           builtin             7   ok          override only (no file)
kpi-report            fired-but-absent    5   —           — not installed

AGENTS / COMMANDS / MCP SERVERS / PLUGIN HOOKS
  ⚠ claude-devkit ships a SessionStart hook injecting CODING-STANDARDS.md every session.

  listing: <computed> chars vs <budget> — nothing capped or dropped
```

## What the census must never do

- **No causal claims.** "Fired 0 times" is a fact. "Not helping you" is not.
- **No cost or token headline.** Not the point of this project.
- **No deletion.** Read-only.
- **No unmeasured number.** Not in output, not in docs. Every earlier draft broke this.

---

## Acceptance criteria

- [x] Plugin skills from `enabledPlugins` + `known_marketplaces.json`, **not a glob**. Both layouts.
      Stale `cache/` distrusted. **Settings precedence specified** across all four files.
- [x] **Plugin agents, commands, and hooks enumerated.** `attributionAgent` is the *larger* channel.
- [ ] Builtins reported; **their count is measured, not guessed.** — Still open: Claude Code's
      compiled-in skills have no file surface at all, so there is nothing to enumerate or count.
      This is a hard limit, not a missed task — see README "Honest limits".
- [x] **Claude Code's own flags and slash commands enumerated** — Plan 4's "don't propose what exists"
      rule is unenforceable without this. **`/insights` is in the inventory.**
- [x] `skillOverrides` enumerated and offered as the universal write path.
- [x] `skillUsage` keys **merged** (bare + namespaced), and its per-repo blindness worked around via
      transcripts.
- [x] `fired-but-absent`, `capped`, `dropped` are states. Budget status computed with no LLM call.
- [x] Own parser; spans deduped; `cwd` read from records; **agentify's own sessions excluded.**
- [x] User-invoked detection matches expanded bodies and prose, not `/name`; unclassifiable counted;
      **no bias toward either answer.**
- [x] Read-only. No causal claim. No cost figure. No unmeasured number.

## The proof

Run it here. **Does it find exactly one enabled plugin, and seven file-backed skills?** If it reports
thirty, it is globbing — and it is wrong in exactly the way the last three drafts were wrong.

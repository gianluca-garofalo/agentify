# agentify — execution plans

Ten plans, written to be executed offline by an agent with no access to the conversation that
produced them.

**Start with [ARCHITECTURE.md](ARCHITECTURE.md).** It pins the shared contracts the plans assume:
package layout, CLI surface, JSON schemas, the memory entry format, dependency decisions
(researched July 2026), a prior-art survey, and twelve cross-plan decisions (skillUsage merging,
probe cwd, hint delivery, the CI-compatible numbers pipeline, the pulse, …). On interfaces, it
outranks the plans; on intent, the plans outrank it.

## How to execute a plan — the protocol

Follow this mechanically. Every step exists because skipping it has already caused a failure once.

1. **Read [ARCHITECTURE.md](ARCHITECTURE.md) end to end, then your entire plan, before writing
   anything.** Not the task you were assigned — the whole plan. The traps are usually in a
   different section than the task.
2. **Check dependencies.** The table at the bottom lists them. A dependency counts as done **only**
   if its plan file carries an `EXECUTED` banner (step 7) and its acceptance boxes are ticked. If a
   dependency is not done, stop and say so — do not "work around" it.
3. **Branch and commit per [Plan 9 Task 2](09-ship.md)**: branch `plan/<n>-<name>`, conventional
   prefixes, no `Co-Authored-By` trailers, every commit green (`pytest` + `ruff check .`), one
   logical change per commit.
4. **Write the test before the code** (repo convention, `CLAUDE.md`). Every acceptance criterion
   that can be tested maps to at least one test; [Plan 8](08-tests-ci.md) lists the required ones.
5. **When the plan disagrees with reality** — the installed CLI, the real filesystem, a schema —
   **the machine wins.** Record what you actually found in `memory/decisions/`, fix the plan text
   in the same PR, and say so in the report. Do not silently do what the plan said anyway, and do
   not silently do something else.
6. **Never invent a number.** If your report needs a figure, write the measurement script first
   ([measurements/README.md](measurements/README.md)); if it can't be scripted, mark it
   `<!-- unverifiable: why -->`.
7. **When every acceptance box is ticked**, add this banner as the first line under the plan's
   title — so a stale plan is never mistaken for a live instruction:
   `> **STATUS: EXECUTED <date> — PR #<n>.**`
   Partial or blocked? Same banner, `PARTIAL`/`BLOCKED`, with one line saying what remains and why.
8. **Write the plan's "Report back" / "The proof" section honestly in the PR description** —
   including negative results. A finding that kills a feature is a good outcome; pretending is the
   project's recurring disease.

Vocabulary lives with its owner: census terms (sources, firing modes, `fired-but-absent`) are
defined in [Plan 2](02-census.md); probe terms (arms, tiers, cohort, scenario) in
[Plan 3](03-trigger-test.md); memory terms (entry types, wikilinks, provenance) in
[Plan 6](06-memory.md). If a term confuses you, read its owner plan — do not guess.

---

## What agentify does

**It keeps your Claude Code tooling honest, and it gets better the longer you use it.**

1. **Tells you which of your skills are dead** — Claude reads only a skill's *description* at
   startup and opens the body if your request matches. If the description doesn't match how you
   actually talk, the skill is silently inert. Forever.
2. **Fixes those descriptions so they fire.**
3. **Reads your history and suggests what you're missing** — but see the decision tree below: the
   right answer is often *not* a new skill.
4. **Closes the loop** — anything it generates gets tested, and fixed if it doesn't fire.
5. **Remembers** — every proposal, every rejection, every test, and above all **how you actually
   phrase things.**
6. **Watches, if you ask it to** — `agentify enable` installs an opt-in session-start pulse:
   free, sub-second, at most one line, only when something changed (a plugin landed, a skill went
   stale, enough new history for a suggest run). Everything that spends or writes still asks.

## The suggester is a decision tree, not a generator

This is the correction that reshaped the design, and it came from a real result.

The suggester read the history and found that the user repeatedly sets up isolated worktrees for
parallel agents. It then **noticed that `claude --worktree` already exists** and identified the
residual gap. Correct on both counts.

But the right output was **not a skill**. The feature exists. The right output is a **hint** — a
line that makes Claude *reach for the thing that already works.*

| What it finds | Correct output |
|---|---|
| A genuine gap; nothing serves it | **Generate** a skill / command / agent → then [test it](05-closed-loop.md) |
| **Already exists natively** (a CLI flag, a builtin) | **A hint, not a skill.** One consented line in `CLAUDE.md` (the `agentify:hints` block — [ARCHITECTURE decision 5](ARCHITECTURE.md); memory alone is useless, Claude never reads it): *"use `claude --worktree <name>` for isolated parallel work."* Cheaper, and it adds no file competing for the listing. |
| **Already exists — but never fires** | **This is the dead-skill case.** Route it to the [trigger test](03-trigger-test.md). |
| Already exists and is used | Nothing. **Remember it**, and stop looking. |

Note the third row: **the suggester and the fixer are the same machine.** A need that is already
served by something that never fires *is* a dead skill. That loop only became visible once we
stopped assuming the output had to be a skill.

## Skills fire from *state*, not only from your words

Measured across every real fire on the development machine: skills fire a **median of ~17
tool-calls after** the user's message. `check` (a lint gate) fires because **Claude finished
editing** — not because anyone asked for linting. Two real fires were preceded by the words *"ok"*
and *"yes please."*

**This is not a defect.** A lint gate *should* fire when edits complete. Forcing skills to be
prompt-triggered would break them.

What it means is about **our instrument**, not your skills:

> **The unit of a test is a SCENARIO — `(state, prompt)` — not a prompt.**

- *prompt-triggered* skill → state is empty. Just ask.
- *state-triggered* skill → **construct the state first** (dirty the tree, edit a file), then probe.
  Or replay the real session up to the trigger point.

And **classify before testing.** From history, or from the skill's own description (*"run after
making changes"* is state-triggered by design). **Never test a skill with the wrong scenario, and
never "fix" one that is working.** A naive one-shot probe scores `check` at 0/20 and rewrites a
skill that works perfectly. That is the one way this tool could actively harm someone, and it is one
classifier away from being impossible.

## Verified facts

Checked against Claude Code 2.1.202, the binary, and real transcripts by four independent reviewers.
**Re-verify anyway.** Several entries here were wrong in earlier drafts.

| Fact | |
|---|---|
| **The listing budget drops skills.** `skillListingBudgetFraction` (default 0.01) truncates, and when that isn't enough demotes to **name-only**, ranked by recency-decayed usage: `score = usageCount × max(0.5^(daysSinceLastUse/7), 0.1)`. **`usageCount: 0 ⇒ score 0 ⇒ bottom, unconditionally.** Builtins are **exempt**. | Decompiled from the binary |
| ⇒ **A brand-new skill is pinned at the bottom of the listing** until something makes it fire — and being demoted is what stops it firing. | Follows directly |
| **`skillOverrides`** — a native settings key, 4-value enum: `on` / `name-only` / `user-invocable-only` / `off`. Works on **everything, including builtins.** **It is SUPPRESSION, not REPAIR** — there is no field for a replacement description. | Verified live, user + project level |
| ⇒ **Project `.claude/settings.json` is committable** ⇒ `skillOverrides` is a **team-wide skill policy in git, code-reviewed.** Reviewers called this the best product idea in the set. | Verified |
| `CLAUDE_CONFIG_DIR=<tmpdir>` gives a clean sandbox — **but it also relocates `.claude.json`, so the sandbox has NO `skillUsage`**, and Claude Code **writes usage back into it as tests run.** ⇒ **seed it, and use a fresh config per prompt**, or the instrument poisons itself. | Verified — reproduced |
| The sandbox needs `~/.claude/.credentials.json` copied in, or it fails `Not logged in`. | Verified |
| **A positive probe takes 31–45 s** (7–10 turns — the model picks up the skill and starts working). An earlier draft claimed 13 s; **that was a *negative*-prompt number.** | Measured |
| ⇒ **Kill the process on the first tool call** (`--output-format stream-json`). You only need to know *which* skill fired, not let it do the work. | Should cut a run to well under 10 s — **measure it** |
| **One cohort run scores every skill at once.** Cost is **O(prompts), not O(skills × prompts)** — and the **collision matrix falls out for free.** It is the only way to get it. | The key scheduling insight |
| Slash commands are **expanded into the skill body** before reaching the transcript — you cannot grep for `/name`. | Verified |
| `~/.claude.json` has `skillUsage`, **but keys collide** (bare + namespaced for the same skill; two project skills named `check` share one counter). | Verified |
| Claude Code ships **`-w, --worktree`** natively. | Verified — this is why the census must know the CLI's own commands |
| **Transcripts expire: `cleanupPeriodDays` (default 30) deletes session files at startup.** Every transcript-derived count is a ~30-day windowed count, and vocabulary mining races the TTL. | Verified — settings docs + observed on this machine (oldest transcript: 27 days) |
| There is no `--skills` flag. `--output-format json` can emit invalid control characters (`json.loads(..., strict=False)`). | Verified |
| ⚠ **Whether `claude -p` auto-triggers skills headlessly at all is contested upstream** — two issues (#32184, #36570) report 0% recall, closed as not-planned; one published measurement (Feb 2026) got 50–55% activation only with `--allowedTools Skill --permission-mode bypassPermissions --max-turns 1`. Our own 31–45 s positive-probe timings imply firing worked here. | **Unresolved — [Plan 0](00-validity-experiment.md) Experiment Zero settles it before anything is built on it** |

## The rules

**Rule 1 has been broken in five consecutive drafts — including the draft that added a rule about
breaking Rule 1.** Prose vows have failed. So:

1. **Every number lives in a script.** `plans/measurements/<name>.py` prints it; the figure is cited
   beside it. **CI fails if a number in a `.md` disagrees with the script that claims to produce
   it.** A rule is not a rule until a machine can fail you for it. See [Plan 8](08-tests-ci.md).
2. **A failed grep is not a verification.** *"It does not do X"* is a claim. A previous draft wrote a
   confident negative into a table labelled *Verified*, and it was false.
3. **Classify before you test. Never "fix" a working skill.**
4. **Report counts. Never infer causation from usage.**
5. **Never silently modify a user's file.**
6. **Respect the rate limit.** Probes are 31–45 s and run on the user's OAuth token — it burns their
   *quota*, not their wallet. Dry-run, cap, cache, prioritise. And **passive first**: never probe a
   question the transcripts already answer; prefer deploy-and-watch over probes when validating a
   rewrite of an already-dead skill; probe with Haiku if Plan 0's model-dependence verdict allows
   it. Quota is the exception, not the default.

## What failed before (do not rebuild these)

- **v0.2 (shipped):** an MCP server that did nothing. `.mdc` files (Cursor's format). Config at
  `.claude/mcp.json` (Claude Code reads `.mcp.json` at the root) — so it never connected. `verify`
  unconfigured ran `true` and reported "all tests pass" forever. `CLAUDE.md` announced nine skills;
  Claude Code loads none of them.
- **v0.3:** the test suite as a fitness function. Statistics can never reach significance; the signal
  was confounded; it would have deleted its own output.
- **v0.4:** mine n-grams over tool calls. Run for real, it proposed `/pkill-pgrep`.

## The plans

| # | Plan | Depends on | |
|---|------|-----------|---|
| 1 | [Demolition](01-demolition.md) | — | Fix the genuinely broken repo. **All four reviewers, all four rounds, unanimous.** 2–3 days. |
| 2 | [Census](02-census.md) | 1 | Inventory everything — including **firing-mode classification** and Claude Code's own native flags. The sink: 2.5–3 weeks. |
| 0 | [Validity gate](00-validity-experiment.md) | 2 | **A GATE.** Opens with Experiment Zero: can `claude -p` trigger skills headlessly at all (contested upstream)? Then: does the sandbox predict reality? 2–3 days. If it fails, Plans 3 and 5 don't get built. |
| 3 | [Trigger test](03-trigger-test.md) | 2, **0** | The instrument. Scenario-based, cohort-primary. 1.5–2 weeks. |
| 4 | [Suggest](04-suggest.md) | 2, 6 | The decision tree. 4–6 days. |
| 5 | [Closed loop](05-closed-loop.md) | 3, 4, 6 | Generate → test → fix → deliver. 1.5 weeks. |
| 6 | [Memory](06-memory.md) | 1 | **What makes the loop close.** Local markdown, second-brain style, with a linter. 4–5 days. |
| 7 | [Docs](07-docs.md) | all | |
| 8 | [Tests & CI](08-tests-ci.md) | 1 | Including the number-enforcement CI. |
| 9 | [Ship](09-ship.md) | runs alongside | History rewrite (archive v0.2, fresh `main`), commit discipline, the PyPI name problem (**`agentify` is taken** — verified 2026-07-14), versioning, release + packaging hygiene. Its Task 1 runs **before** Plan 1's first commit. |

**Order: 9.1 (history) → 1 → 2 → 6 → 0 → 3 → 4 → 5 → 7/8 → 9 (release).**

Plan 1 is independent — **do it today.** Plan 6 (memory) is small and everything downstream writes
to it. Plan 0 gates 3 and 5.

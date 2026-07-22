> **STATUS: EXECUTED 2026-07-19 — reconciled after rework. Real probe engine (`claude -p`
> stream-json, kill-on-first-tool), dry-run passive-first that never calls `claude`, cohort pass +
> collision matrix, solo pass only for 0/n, all three diagnoses reachable, probes sourced from
> vocabulary/body — never the skill name (mirror guard), `test --new PATH` reads the real
> `SKILL.md`, outcomes written to `memory/tests/`, control arm asserted clean. Several things are
> still not done — see the unticked boxes below — and live validation remains gated by
> [Plan 0](00-validity-experiment.md), which has not been run.**

# Plan 3 — The trigger test

**Depends on Plan 2 (census) and Plan 6 (memory). GATED BY [Plan 0](00-validity-experiment.md).**

The instrument. It found a real bug on the first prompt anyone ever ran, on a seven-skill machine:
asked to *"commit my working tree changes with a good message"*, **two** skills fired — `commit` and
`check`. They are competing for the same request. You cannot see that by reading the files.

---

## The scenario model — read this first, it is the whole design

**Skills do not only fire on your words. They fire on Claude's state.**

Measured across every real fire on the development machine: the median gap between the user's message
and the skill firing is **~17 tool-calls.** `check` (a lint gate) fires because **Claude finished
editing** — not because anyone mentioned linting. Two real fires were preceded by *"ok"* and *"yes
please"*.

**This is not a defect.** A lint gate *should* fire when edits complete. If we forced skills to be
prompt-triggered we would break them.

What it means is about the **instrument**:

> **The unit of a test is a SCENARIO — `(state, prompt)` — not a prompt.**

| Firing mode | How to test it |
|---|---|
| **prompt-triggered** | State is empty. Just ask. |
| **state-triggered** | **Construct the state first** — dirty the tree, edit a file, leave a failing test. *Then* probe. Or replay the real session up to the trigger point. |
| **never fired** | No history to classify from. **Classify from the skill's own description/body**: *"run after making changes"* is state-triggered by design; *"when the user asks about X"* is prompt-triggered. Build the matching scenario. |

## Classify before you test. This is the safety guardrail.

**A naive one-shot probe scores `check` at 0/20 — and Plan 3 then offers to rewrite a skill that
works perfectly.** That is the one way this tool can actively harm someone.

So, from [Plan 2](02-census.md)'s firing-mode classification:

- **Never test a skill with the wrong kind of scenario.**
- **Never rewrite a skill you could not validly test.** Report it as *"state-triggered — not testable
  by a prompt probe"* and stop. Honest, cheap, and it is the difference between an instrument and a
  hazard.
- Write the decision to `memory/decisions/` so the next run doesn't re-derive it — or worse, forget.

---

## Passive first: the corpus outranks the sandbox

Real sessions are better ground truth than any probe — they are the very thing the sandbox tries
to predict — and they are free. So, before anything is scheduled:

> **Never probe a question the transcripts already answer.**

- A skill with real, organic fires is scored **from history**. No probe. Collisions are visible
  there too — two skills attributed within the same span.
- Probes are reserved for what history *cannot* answer: **never-fired** skills, a **rewritten**
  description, a **generated** candidate ([Plan 5](05-closed-loop.md)'s gate), and a
  watchdog-flagged neighbourhood where the history predates the change.
- The cohort pass still runs — but its probe pool is the **residue** after passive answers, not
  the full pool. The dry-run must print both: what was answered from the corpus for free, and
  what will burn quota.

This inverts the cost structure: quota is the exception, not the default. It is also why
[Plan 6](06-memory.md)'s `tests/` entries record *how* a verdict was reached (`passive` vs
`probe`) — a passive verdict goes stale when the skill set changes; a probe verdict goes stale
when the description does.

## Scheduling: one cohort run scores every skill at once

This inverts the cost model, and it is the key insight of the whole plan.

In the **cohort arm** all the user's skills are loaded — so **a single probe tells you which of them
fired.** The unit of work is the *prompt*, not the *(skill, prompt)* pair.

| | Naive | Cohort-primary |
|---|---|---|
| Cost | O(skills × prompts) | **O(prompts)** |
| The collision matrix | not obtainable | **falls out for free** |

And the collision matrix **is the product.** It is the only way to get it.

**The schedule:**

1. **Cohort pass** — run the whole probe pool **once**, against the user's real skill set. Score every
   skill simultaneously. Emit the collision matrix.
2. **Solo pass** — *only* for skills that fired 0/n in cohort, to separate **"broken description"**
   from **"out-competed."** A handful of skills, not all of them.

## The three arms

| Arm | Contents | Question | Detects |
|---|---|---|---|
| **control** | nothing | Is the sandbox clean? | A leaking sandbox. **Assert this before trusting any number.** |
| **cohort** *(primary)* | the user's full enabled skill set, **real `skillUsage`**, real listing budget | Does it fire in the world it lives in? | **Collision** and **listing demotion** |
| **solo** | only the skill under test | *Can* this description fire at all? | A description Claude would never match |

A skill that fails **solo** has a broken description. A skill that passes solo but fails **cohort** is
being *out-competed* — and the fix may be to narrow the **competitor**, not the victim.

---

## The sandbox — and three bugs that would have produced silent garbage

There is **no `--skills` flag**. Skills resolve from project, user, and every enabled plugin at once.
The only isolation is `CLAUDE_CONFIG_DIR`.

```bash
TMPCFG=$(mktemp -d)
cp ~/.claude/.credentials.json "$TMPCFG/"        # (1) REQUIRED
chmod 600 "$TMPCFG/.credentials.json"
seed_skill_usage "$TMPCFG/.claude.json"          # (2) REQUIRED for the cohort arm
CLAUDE_CONFIG_DIR="$TMPCFG" claude -p "$PROMPT" $PROBE_FLAGS
```

**`$PROBE_FLAGS` is not yours to choose — it is [Plan 0](00-validity-experiment.md) Experiment
Zero's output**, read from `memory/decisions/probe-flags.md`. Headless auto-triggering is
*contested upstream* (two issues report 0% recall under `-p`; a published measurement got 50–55%
only with `--allowedTools Skill --permission-mode bypassPermissions`). If Plan 0 found firing only
under a forced-choice flag set, every score this instrument prints is an upper bound — print that
caveat with the scores.

**Probe cwd and skill placement** follow [ARCHITECTURE.md](ARCHITECTURE.md) decision 4: probes run
in a scratch *project* directory (never the user's repo); user-level skills go to
`$TMPCFG/skills/`, plugin material + `enabledPlugins` into `$TMPCFG`, project skills into
`<scratch>/.claude/skills/`. State construction — dirty tree, failing test — happens in the
scratch project.

**What counts as "fired"** is decision 3: the first `tool_use` event in the stream is read; the
skill-invocation tool ⇒ fired (with the skill name from its input); any other tool ⇒ didn't.
Verify the event shape against the installed CLI on day one and record it in `memory/decisions/`.

**(1) Credentials.** `CLAUDE_CONFIG_DIR` overrides `~/.claude` **including OAuth**. Without the copy
the run fails `"Not logged in"`. This is in no documentation. Treat the copy as a secret: temp dir,
`chmod 600`, **delete on exit**, never log.

**(2) The sandbox has no `skillUsage` — so the cohort arm simulates the drop mechanism against all
zeros.** The listing demotes least-used-first (`score = usageCount × max(0.5^(days/7), 0.1)`), and a
fresh `CLAUDE_CONFIG_DIR` starts with **no usage data at all**. Every skill scores 0; the ranking is
degenerate; the cohort arm reproduces the user's skill *set* but not their skill *listing*.
**Seed `$TMPCFG/.claude.json` with the real (key-merged) `skillUsage`.**

**(3) The sandbox poisons itself. Verified — reproduced.** Claude Code **writes `skillUsage` back**
into the temp config as probes run. So probe #20 is scored under a *different listing* than probe #1:
skills that fired early get promoted, skills that didn't get demoted. **The measurement changes the
thing it measures, monotonically, biased toward confirming whatever fired first.**

> **Fresh temp config per probe** (a `mktemp -d` and a credentials copy — costs nothing), or reset
> `skillUsage` to the seeded baseline between probes. **And randomise probe order**, so a residual
> ordering effect is detectable rather than baked in.

**Assert the control arm fires nothing** before trusting any result.

## Quota discipline

**A positive probe takes 31–45 seconds** (the model picks up the skill and starts working — 7–10
turns). An earlier draft claimed *"~13 seconds, measured"*; **that was a negative-prompt number**, and
every figure built on it was optimistic by 3×.

It runs on the user's **OAuth token** — so it burns their **rate limit**, not their wallet.

- **Kill on the first tool call.** `--output-format stream-json`; the moment a `tool_use` appears,
  read it (`Skill` ⇒ fired; anything else ⇒ didn't) and **kill the process.** You never need the model
  to do the work. This should cut a probe to well under 10 s — **measure it and put the number in
  `measurements/`.**
- **`test --all` is never the default** and never runs unprompted.
- **Dry-run first.** Print the probe count and estimated wall-clock **before spending anything**.
- **Prioritise:** `(never fired) ∩ (prompt-triggered or classifiable) ∩ (fixable)`.
- **`--max-runs` / `--budget-minutes`** — hard caps that **say what was dropped.**
- **Cache** on (description, body, cohort skill set, seeded usage, model, prompt, state-spec) —
  the exact key is pinned in [ARCHITECTURE.md](ARCHITECTURE.md). Nothing unchanged is re-run.
- **Checkpoint and resume.** A rate-limit error must never lose work.
- **Report `n` honestly.** If ground truth gives six probes, run six and print `n=6`. A small honest
  n beats a large invented one.

---

## Where the probes come from — and the mirror

> **The description is what is under test. It cannot also be the test set.**

Generate prompts from the description and you have a mirror: *"Database migration helper"* → the
generator writes *"help me with a database migration"* → fires 20/20 → **healthy**. Meanwhile the
user really says *"alembic is complaining about a duplicate revision"* — a phrasing the generator
**could not produce, because the description doesn't contain the word alembic.**

| Tier | Source | Defect — handle it, don't ignore it |
|---|---|---|
| **1. `memory/vocabulary/`** | **How the user actually phrases things**, mined from transcripts ([Plan 6](06-memory.md)) | **The best source, and it grows.** Thin today, rich in three months. |
| **2. Organic real fires** | Messages that preceded a *real* fire | **Heavily contaminated.** Most fires on this machine were preceded by a message *naming* the skill (*"use our /commit skill"*) — those test **obedience, not triggering.** Exclude them. Also exclude large tool-call gaps (the message wasn't the trigger) and continuations (*"ok"*, *"yes please"*). After filtering, the supply for file-backed skills on this machine is **near zero** — [Plan 0](00-validity-experiment.md) confronts this. |
| **3. Ask the user** | *"Give me three ways you'd ask for this."* | One prompt. **The only clean source for a never-fired skill.** But nobody has checked whether user-*imagined* phrasing predicts user-*actual* phrasing. [Plan 0](00-validity-experiment.md) must test this. |
| **4. The skill's body** | What it actually does | **A weaker mirror, not a non-mirror.** Same author, same day — errors are correlated. It usually carries domain vocabulary the description lacks (the real gain), but **bodies describe procedures and users describe symptoms.** Prompt explicitly for *first-person, symptom-shaped* phrasings. |
| **5. The description** | — | **Forbidden.** |

**Print the tier with every score.** A body-derived 18/20 and a vocabulary-derived 5/6 are not the
same claim.

Test **negatives** too — prompts that should *not* fire it. A skill that fires on everything is as
broken as one that fires on nothing. Prefer **near-miss** negatives — adjacent topic, same domain
vocabulary, genuinely shouldn't fire — over random ones; this is Anthropic's own `skill-creator`
eval taxonomy (should-trigger + near-miss should-not-trigger), and near-misses are the only
negatives that can catch an over-broad description.

## The pre-flight: `agentify test --new <path>`

The skill-author's moment, and probably the habit that carries adoption: *"I just wrote a skill —
does it fire, before I commit it?"* Write skill → `agentify test --new` → commit, the way code
gets `pytest` before push.

- The skill has no history, so probes are tier 3 (ask-the-user — three phrasings, one prompt) +
  tier 4 (body-derived, symptom-shaped). Tier printed, as always.
- Runs **solo** (can the description fire at all?) then **cohort** (does it survive the user's
  real skill set — collisions, listing budget?). The verdict names which stage failed and why:
  *"fires solo 3/3; in cohort it collides with `commit` on 2/3 prompts."*
- It reads the skill from `<path>`, not from the census — the file needn't be installed yet; the
  sandbox copies it into the scratch project.
- Same quota rules, same dry-run, same honest `n`.

This is also [Plan 5](05-closed-loop.md)'s delivery gate wearing a CLI flag — same machinery, so
it costs nothing extra to expose.

## Fixing what doesn't fire

Three different bugs, three different fixes:

| Diagnosis | Fix |
|---|---|
| **Fails solo** | The description is the bug. Rewrite it — using the user's real vocabulary from memory. |
| **Passes solo, fails cohort** | It is being **out-competed.** Show both descriptions. The fix may be narrowing the **competitor**. |
| **Demoted by the listing budget** | **No rewrite helps.** It isn't being offered to the model at all. Free listing space with `skillOverrides` on skills that don't need to auto-fire. |

Accept a rewrite **only on strict improvement, measured on probes the rewriter has not seen.** (This
is SkillOpt's criterion — *"SkillOpt: Executive Strategy for Self-Evolving Agent Skills"*,
[arXiv 2605.23904](https://arxiv.org/abs/2605.23904), verified July 2026 — and note an earlier
draft cited that paper and **dropped the word "held-out."** Anthropic's own `skill-creator`
independently optimises descriptions on a 60/40 train/held-out split: two authoritative precedents
for the same rule.)

**Propose. Never apply silently.** Write the outcome to `memory/tests/<skill>.md`.

### Validating a rewrite without quota: deploy-and-watch

For a rewrite of an **already-dead** skill there is a zero-cost alternative to held-out probing:
apply the rewrite (with consent), then let the watchdog score it on **real usage** over the next
week or two. The downside is bounded by construction — the skill was already dead, so a rewrite
that never fires leaves the user exactly where they started. Offer both paths at the consent
prompt:

- **`probe now`** — minutes, burns quota, held-out sandbox probes.
- **`watch`** — free, slower, and measured on the metric that actually matters: real sessions.

Record the choice, and later the outcome, in `memory/tests/<skill>.md`. A `watch` that shows no
fire after a fortnight of relevant activity re-opens the diagnosis — it does not silently retry.

**Deploy-and-watch is never available to generated artifacts.** [Plan 5](05-closed-loop.md)'s rule
is *never ship a dead skill* — shipping one to find out is exactly the failure it exists to
prevent.

## The write path — routed around, not solved

**Correction.** An earlier draft's heading said *"the write path — solved, via `skillOverrides`."*
It is not solved.

`skillOverrides` is a **4-value enum**: `on` / `name-only` / `user-invocable-only` / `off`. **There
is no field for a replacement description.** So for a broken *builtin*, you can **suppress** it — you
cannot **repair** it. It stays broken; you just stop paying for it.

| Fix | Applies to |
|---|---|
| **Rewrite the description** | Files we can write: project, user, plugin-from-a-repo-the-user-owns |
| **`skillOverrides`** (suppression) | **Everything, including builtins and marketplace clones** |

**But:** `user-invocable-only` is `disable-model-invocation` applied *externally to any skill*, from a
**committable project `.claude/settings.json`** — i.e. **a team-wide skill policy in git,
code-reviewed.** Reviewers called this the best product idea in the set.

---

## Acceptance criteria

- [ ] **[Plan 0](00-validity-experiment.md) has run and passed.** If it hasn't, this is not built.
      — Not run. Plan 0 is deliberately deferred (see its banner); this whole plan is implemented
      and unit-tested against a fake `claude`, but not validated against a real headless firing run.
- [ ] Probes use the flag set from `memory/decisions/probe-flags.md` (Plan 0 Experiment Zero) —
      and if that set is forced-choice (`--allowedTools Skill`), every report carries the
      upper-bound caveat. — No `probe-flags.md` exists yet. `PROBE_FLAGS` in `sandbox.py` is
      currently a hardcoded default, unvalidated on this machine; the upper-bound caveat is printed
      with every result regardless, which is the honest fallback until Plan 0 runs.
- [ ] **Scenario model:** the test unit is `(state, prompt)`. State-triggered skills get their state
      constructed or their session replayed. — Only the refusal half exists: state-triggered skills
      are correctly skipped (see the next box), but nothing constructs state or replays a session to
      actually test one. `loop.py`'s `corpus_root` parameter for future session-replay is accepted
      but explicitly unread.
- [x] **Classify before testing. Never rewrite a skill that could not be validly tested.** Test this.
- [x] **Passive first.** No probe runs for a question the transcripts already answer; the dry-run
      prints what was answered passively vs what will burn quota; `memory/tests/` records
      `passive` vs `probe` for every verdict.
- [ ] **Deploy-and-watch** is offered for rewrites of dead skills — and provably unavailable for
      generated artifacts. — Absent. Every rewrite, including of an already-dead skill, still goes
      back through the probe engine.
- [ ] **Cohort-primary, per-prompt scheduling.** The collision matrix is emitted. — The collision
      matrix is real and emitted. Scheduling is not: `trigger.py`'s `schedule_probes` runs
      roughly one probe per untested skill (`O(skills)`), not the leaner `O(prompts)` design.
- [x] Solo arm used only for skills that fire 0/n in cohort.
- [x] Control arm asserted clean.
- [x] **`skillUsage` is seeded into the sandbox**, and **reset (or the config recreated) between
      probes.** Probe order randomised.
- [ ] Probes killed on the first tool call; the resulting wall-clock is **measured** and lives in
      `measurements/`. — Kill-on-first-tool-call is implemented (`sandbox.py`). The wall-clock
      itself is not measured: `probe_wall_clock.py` exists but its `results.json` entry is recorded
      `"skipped"` — running it for real would spend a live probe, which is exactly what's deferred
      pending Plan 0.
- [ ] Quota: never `test --all` by default; dry-run; hard caps that report what was dropped; cache;
      checkpoint/resume. — Dry-run, hard caps (`--max-runs`/`--budget-minutes`, reporting what was
      dropped), and the probe cache are implemented. Checkpoint/resume is not: an interrupted run
      starts over.
- [x] Probes come from memory-vocabulary / organic (filtered) / ask-the-user / body — **never the
      description.** The **tier is printed** with every score.
- [x] Rewrites accepted only on **held-out** strict improvement, and always proposed.
- [x] The three diagnoses (broken / out-competed / demoted) are distinguished, with different fixes.
- [x] `skillOverrides` is described as **suppression**, not repair.
- [x] Every outcome written to `memory/tests/`.

## The proof

Run it on `commit` and see whether the `check` collision reproduces.

**Do not target `claude-api`** — an earlier draft named it, and it turns out to be compiled into the
binary with no file at all.

Then run it on `check` and confirm the tool **refuses to test it** and says why.

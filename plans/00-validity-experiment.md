> **STATUS: BLOCKED 2026-07-19 — reconciled. The earlier reason no longer holds: the `claude` binary
> (v2.1.205) is installed on this machine. Experiment Zero and Experiments A–C have deliberately
> NOT been run — probes cost the user's OAuth quota (Rule 6), and running them speculatively here
> would have spent that quota before the user could validate on a real project of their own
> choosing. No `memory/decisions/probe-flags.md` or `probe-model.md` verdict exists. Plans 3 and 5
> remain gated on this until the user runs the gate themselves.**

# Plan 0 — The validity gate

**Depends on Plan 2 (needs the transcript parser). 2–3 days — not the half-day an earlier draft
claimed.** It is a **gate**, not a feature. If it fails, [Plan 3](03-trigger-test.md) and
[Plan 5](05-closed-loop.md) do not get built, and you save five weeks. Interfaces and probe
mechanics are pinned in [ARCHITECTURE.md](ARCHITECTURE.md) — read it first.

## What it must answer

Three questions. The second was missing from every earlier draft; the third surfaced from
ecosystem research in July 2026 and is existential:

0. **Can `claude -p` trigger skills headlessly at all, and under which flags?** Two
   anthropics/claude-code issues (#32184, #36570, both closed as not-planned) report **0% recall**
   for headless auto-triggering — skills fire interactively but never under `-p`. Yet a published
   February 2026 measurement got 50–55% baseline activation headlessly with
   `--output-format stream-json --verbose --max-turns 1 --allowedTools Skill
   --permission-mode bypassPermissions`, and this repo's own earlier probe timings (31–45 s
   positives) imply firing worked here. The discrepancy is probably flag-, version-, or
   auth-dependent. **Nothing else in this plan runs until this is settled on the installed CLI.**
1. **Does the sandbox predict reality?** If a skill fires in a `CLAUDE_CONFIG_DIR` probe, does it fire
   in a real session — and vice versa?
2. **Does *ask-the-user* predict reality?** For a never-fired skill, [Plan 3](03-trigger-test.md)'s
   only clean probe source is *"give me three ways you'd ask for this."* **Nobody has checked whether
   a user's imagined phrasing matches their actual phrasing** — and the tool's founding premise is
   that this person's model of how they talk is *wrong*. If Q2 fails, tiers 1–4 all collapse and
   there is no instrument.

---

## Experiment ZERO — headless triggering exists

Take one skill that verifiably fires interactively (`commit`). In the sandbox, run a prompt known
to fire it, under a small grid of flag sets:

| Arm | Flags |
|---|---|
| bare | `-p --output-format stream-json` |
| spence | `-p --output-format stream-json --verbose --max-turns 1 --allowedTools Skill --permission-mode bypassPermissions` |
| no-cap | spence minus `--max-turns 1` |

A few repeats each (record n). Outcomes:

- **Some arm fires** → that flag set becomes THE probe invocation, recorded in
  `memory/decisions/probe-flags.md` and used by every experiment below and by
  [Plan 3](03-trigger-test.md). Note whether `--max-turns 1` suppresses or merely truncates firing.
- **No arm ever fires** → **the instrument is impossible on this CLI version. Stop. Report.**
  Plans 3 and 5 are cancelled; the census ([Plan 2](02-census.md)), suggester
  ([Plan 4](04-suggest.md)) and memory ([Plan 6](06-memory.md)) still stand on their own.

Also record: does `--allowedTools Skill` distort the measurement? It removes the model's option to
do the work *without* the skill — acceptable for "can this description fire", wrong for collision
measurement. If the spence arm is the only one that fires, say so in every report Plan 3 emits: the
cohort arm then measures *forced-choice* firing, an upper bound.

## Why the obvious experiment does not work

An earlier draft said: *"Use `commit` — it fired 9 times, and we have the messages that preceded each
fire."* Then it applied its own filters: exclude messages that name the skill, exclude large
tool-call gaps, exclude continuations.

A reviewer ran exactly that. **On `commit`, it yields ZERO usable prompts.** Every one of its fires
was preceded by a message naming the skill. Across the *whole machine*, the clean organic supply is
about **four prompts**, two of which belong to a builtin that cannot be tested and one to a skill that
no longer exists.

**The gate, as written, had n = 0 on its own chosen subject.** And the likely failure was not that
someone reports that — it is that an implementer, finding nothing, quietly backfills with the
skill-naming prompts the plan forbids, scores 20/20, and declares the instrument sound.

> **That is the shape of every failure this project has had: run the measurement on the only data that
> makes it look like it works.**

## The fix: use the negatives

The design starved itself by discarding 98% of the corpus. There are ~800 real user messages, and
`commit` fired on about a dozen of them. **You don't need organic *fires* to validate a sandbox — you
need *agreement* between sandbox and reality across labelled turns, and the overwhelming majority of
those labels are "did not fire."**

### Experiment A — turn-level agreement

1. For every real user turn in a session where skill **S** was present, label it:
   **did S fire within ≤3 tool-calls?** (yes = positive, no = negative). No gap-guessing, no organic
   filtering.
2. Sample ~40 negatives plus **every** positive.
3. Replay each message in the sandbox — **cohort arm**, with seeded `skillUsage`, fresh config per
   probe ([Plan 3](03-trigger-test.md)).
4. Report the **confusion matrix.**

n ≈ 44. Roughly 25–35 minutes. **It uses the data we actually have.**

| Result | Meaning | Action |
|---|---|---|
| Agrees on both axes | The sandbox generalises. | Build Plan 3. |
| Fires where reality fired, but **also fires where reality stayed quiet** | The sandbox is over-eager — real sessions have context that *suppresses* firing. | Usable, but every score is an upper bound. Say so in the output. |
| **Misses real fires** | The sandbox cannot reproduce the trigger — almost certainly because the trigger was **state**, not the prompt. | **This is the expected result for state-triggered skills, and it is not a failure.** It is the evidence for the scenario model: the instrument's domain of validity is prompt-triggered firing. Restrict Plan 3 accordingly. |
| No agreement anywhere | The instrument measures its own sandbox. | **Stop.** Report it. Plans 3 and 5 do not survive. |

### Experiment B — does ask-the-user predict reality?

The only skill on the development machine with any organic prompts is `kpi-report` (which has no file
— use it anyway; we are validating the *method*, not the skill).

1. Ask the user: *"Give me three ways you'd ask for a KPI report."*
2. Compare against the real messages that actually preceded its fires.
3. Do the imagined phrasings **fire the skill** in the sandbox? Do the real ones?

**If imagined ≉ actual, Plan 3's only clean probe source for never-fired skills is invalid**, and the
description-repair feature has no ground truth. That is the single most important unknown left in the
project, and it costs one prompt to test.

### Experiment C — the drop path has never been observed

On the development machine the listing budget **does not bind**: the skill listing is well under the
1% budget, so `budgetMode` is `"fits"` and **nothing is ever demoted.**

So a naive Plan 0 will report `solo ≈ cohort` and conclude the sandbox generalises — **having never
exercised the drop path at all.**

**Synthesise an over-budget config:** generate ~130 dummy skills with realistic description lengths,
seed varied `skillUsage`, and confirm (a) `budgetMode` flips to `priority`, and (b) the set of skills
the model can actually see matches what our own scoring function predicts:

```js
score(s) = usageCount × max(0.5^(daysSinceLastUse / 7), 0.1)   // 0 if never used
// sort desc; keep full descriptions while budget remains; the rest → name-only
```

If you do not do this, **state plainly in the docs: "the drop path is implemented from the binary and
has never been observed."** Silently untested is not acceptable.

## Also measure

- **Wall-clock per probe**, with kill-on-first-tool-call. Put it in `measurements/`. Every quota
  figure depends on it, and the last one was wrong by 3×.
- **Is firing model-dependent? This one produces a decision, not just a number.** Re-run the
  Experiment A set under `--model haiku` — same seeded configs, same prompts, same probe flags.
  Compare fire/no-fire agreement against the user's model, on both axes, and write the verdict to
  `memory/decisions/probe-model.md`:
  - **Agrees** ⇒ [Plan 3](03-trigger-test.md)/[Plan 5](05-closed-loop.md) probes **default to
    Haiku**. Subscription limits weigh Haiku far less; combined with passive-first, steady-state
    quota use approaches zero.
  - **Disagrees** ⇒ probes must use the model the user actually runs, the caps are permanent, and
    the decision file says so.

  Either way, the verdict carries its `n`. And it is per-CLI-version knowledge, not a law of
  nature — the watchdog should invalidate it when the user's default model changes.

## Acceptance criteria

**None of the boxes below are checked. They await a real `claude` run by the user — deliberately
deferred, not attempted and failed.**

- [ ] **Experiment Zero run first**: the working probe flag set is established on the installed
      CLI and written to `memory/decisions/probe-flags.md` — or the "no arm fires" stop verdict is
      reported and Plans 3/5 are cancelled.
- [ ] **Turn-level labelling** — positives *and* negatives — not organic-fire extraction.
- [ ] Confusion matrix reported, with **n**.
- [ ] Experiment B run: **does ask-the-user predict actual phrasing?**
- [ ] Experiment C run, **or** the untested drop path is stated plainly in the docs.
- [ ] Sandbox uses seeded `skillUsage` and a fresh config per probe.
- [ ] Wall-clock and model-dependence measured; both land in `measurements/`, and the
      model-dependence verdict (probe with Haiku, or not) is written to
      `memory/decisions/probe-model.md` with its `n`.
- [ ] **A written verdict**, including "insufficient ground truth" as a legitimate outcome.

## Report back

**State the verdict plainly, including if it is bad.** A finding that the sandbox does not predict
reality kills two plans and saves five weeks. That is a **good outcome**, not a failure — and this
project has a long track record of building elaborate machinery on premises nobody checked.

**Do not backfill the test set to make the gate pass.** That is the failure this gate exists to
prevent, and it would be the fifth time.

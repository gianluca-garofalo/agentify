> **STATUS: EXECUTED 2026-07-19 — reconciled after rework. Real firing gate (no more
> `len(list) > 0` fake — delivery requires an actual held-out clean fire), held-out split, bounded
> retry, a `/command` fallback that names the downgrade, fallback-rate/generate-vs-hint tracking,
> demotion detection that suggests `skillOverrides`, wired to the CLI as `agentify fix <skill>`,
> and a state-triggered skill is never modified. The watchdog's per-neighbourhood re-test is
> partial — see the unticked box below — and deploy-and-watch (Plan 3) is still absent.**

# Plan 5 — The closed loop

**Depends on Plans 3 (test), 4 (suggest), 6 (memory). Gated by [Plan 0](00-validity-experiment.md).**

## The rule

> **Never ship a dead skill.**

Anything agentify generates is **tested before it is offered.** If it doesn't fire, the description is
rewritten and it is tested again. If it still doesn't fire, **it is not offered as a skill**, and the
user is told why.

This is the fix for the failure that killed two earlier designs. Both generated skills and hoped.
Generated skills are exactly the class that never auto-fires — so they sat inert, and the "delete what
never fires" rule then deleted them. **Generate → invisible → deleted → repeat.**

## What must burn quota here — and what must not

The delivery gate is the one probe spend that cannot be designed away: a **generated** skill has
no history, and shipping it to find out is the failure this plan exists to prevent. Everything
else is cheaper elsewhere — skills with organic fires are scored passively from the transcripts,
and rewrites of *existing* dead skills can take [Plan 3](03-trigger-test.md)'s
**deploy-and-watch** path (apply with consent, score on real usage; bounded downside — the skill
was already dead). If [Plan 0](00-validity-experiment.md)'s model-dependence verdict allows it,
the gate itself runs on Haiku (`memory/decisions/probe-model.md`). Quota spend in this plan is
the gate — only the gate.

## Most needs never reach this loop, and that is correct

[Plan 4](04-suggest.md) is a **decision tree**. Only its first branch — *a genuine gap, nothing serves
it* — produces an artifact. The others produce a **hint**, or route to the [trigger
test](03-trigger-test.md), or do nothing.

So the loop fires **rarely**, by design. That is a feature: the cheapest correct answer to *"you keep
doing X"* is usually *"here's how to reach the thing that already does X."*

**Be honest about the ratio and track it.** On the development machine the one validated proposal
(`/worktree`) went down the **hint** branch. If, after real use, the generate branch never fires, the
generator half is vapour — and you want to know that in week three, not month three.

---

## Two things that nearly broke this plan

### 1. Testing on the messages you generated from is a **training score**

An earlier draft had [Plan 4](04-suggest.md) collect the user's real messages **M**, write a
description **from M**, then test it **on M** — and called this *"trivially solved, and the reason the
loop is honest."*

**It is trivially solved because it is trivially circular.** The description was *fit to* those
prompts. Of course it fires on them. That says nothing about the *next* phrasing, which is the only
one that matters.

**Hold out:**

- Plan 4 collects **K** motivating messages.
- **Fit on ⌊K/2⌋. Test on the rest. A message never appears in both.** (Anthropic's own
  `skill-creator` optimises descriptions on a 60/40 train/held-out split, and SkillOpt
  [arXiv 2605.23904] accepts edits only on strict held-out improvement — this design has two
  independent precedents; cite them in the docs.)
- **The rewriter never sees the test half.** Three rewrites against a visible test set is
  keyword-stuffing.
- **Report `n` honestly.** K is often small (3–15), so the holdout leaves **n = 1–7**. Print `4/6,
  n=6`. **Do not manufacture probes to reach 20** — that reintroduces the mirror.
- **Say what n=6 can and cannot do.** It is adequate to catch the rewriter copying the evidence
  verbatim. It is **not** evidence the skill works. Do not let a reader over-read it.
- Supplement with **ask-the-user** ([Plan 3](03-trigger-test.md) tier 3) — genuinely independent, one
  prompt. **But note [Plan 0](00-validity-experiment.md) must first establish that imagined phrasing
  predicts actual phrasing.** If it doesn't, this whole plan has no ground truth.

### 2. A generated skill is **pinned to the bottom of the listing**

The listing demotes least-used-first: `score = usageCount × max(0.5^(days/7), 0.1)`. A brand-new skill
has `usageCount: 0` ⇒ **score 0** ⇒ bottom, unconditionally. **And being demoted to name-only is what
prevents it from ever firing**, which keeps its usage at zero.

So a skill can pass its trigger test in a **solo** sandbox — where the listing is tiny and nothing is
demoted — and then be silently reduced to a bare name the moment it lands in a real, over-budget
config.

> **Therefore the delivery test runs in the COHORT arm**, with the user's real skill set, real
> `skillUsage` (seeded — see [Plan 3](03-trigger-test.md)), and real listing budget. **A solo pass is
> necessary and not sufficient.**

If the cohort arm shows the new skill would be demoted, **say so**, and offer the real remedy: free
listing space with `skillOverrides` on skills that don't need to auto-fire.

---

## The pipeline

```
   Plan 4: a genuine gap → a candidate, with K real user messages as evidence
        │
        ├── SPLIT:  fit = ⌊K/2⌋      test = the rest        (never overlap)
        │           (+ ask the user for 3 more phrasings — independent ground truth)
        ▼
   generate the artifact  ← from the FIT set only
        │
        ▼
   TEST in the COHORT arm  (real skill set, seeded usage, real listing budget)
        │  positives = the TEST set. The generator has never seen these.
        │
        ├── fires · no collision · not demoted   ──▶   OFFER IT
        │
        └── fails
                │
                ├── rewrite  (rewriter sees the fit set and the failures — NEVER the test set)
                │   retry, bounded: 3
                │
                └── still failing ──▶ DO NOT OFFER AS A SKILL
```

## When it fails three times

**The `/command` fallback is a semantic downgrade, and an earlier draft oversold it.**

A command sets `disable-model-invocation: true` — which means **Claude can never reach for it.** So
the artifact failed because Claude wouldn't reach for it, and the "remedy" makes that permanent and
hopes the user remembers the name.

That is a real answer to a **different question.** Say exactly that:

> *"I can't write a description that makes Claude reach for this on its own. Here it is as a
> `/<name>` command — you invoke it by name, so triggering doesn't apply. But you'll have to remember
> it exists; I can't remind you."*

**Track the fallback rate. Print it.** And note: `~/.claude/commands/` is **empty** on the development
machine — the user has never written a command. The fallback ships into a channel with a demonstrated
adoption rate of zero. Do not pretend otherwise.

## Commands are exempt from the trigger test

A command is invoked by name. It always fires, because the user fires it. **There is nothing to test.**

What a command needs is **a name the user will remember** — that is its actual failure mode — and
**discoverability**, because a `disable-model-invocation` command is not in the model's context, so
Claude cannot remind them. `agentify list` is the answer, and it is a weak one.

---

## Where a delivered artifact lands

The evidence messages carry `cwd`. If they come from **one repo**, the skill is offered into that
project's `.claude/skills/<name>/SKILL.md`; if they span repos, into `~/.claude/skills/`. Say
which and why at the consent prompt, and let the user override. (A project skill in the wrong repo
never fires; a user skill for a project-specific need pollutes every other project's listing.)

## The watchdog

**Not a daemon** ([ARCHITECTURE.md](ARCHITECTURE.md) decision 6): every `agentify` command starts
by diffing the current inventory against `memory/inventory/`, and *offers* the affected re-test
when something changed. Nothing runs unattended, nothing polls.

**But it has a delivery channel when the user opts in** (decision 12): `agentify enable` installs
the SessionStart **pulse**, so the same diff runs at each session start and its one-line offer
reaches the user without them remembering agentify exists — *"`deploy` (plugin) installed;
`fix-migrations` may be out-competed: `agentify test fix-migrations`"*. The pulse only ever
speaks; probes, rewrites, and suppressions stay consent-gated. This is the difference between a
watchdog and a report the user stopped reading: the trigger is theirs to install, one command to
remove.

Re-test **on change**, never on a schedule. (Probes are 31–45 s and run on the user's rate limit.)

| Trigger | Why |
|---|---|
| A description is edited | Obviously |
| **A new skill or plugin is installed** | **The important one.** It can steal an existing skill's trigger space **and** push the listing over budget, demoting a *different* skill. Two failure modes, one event. |
| A skill is uninstalled | Something that was out-competed may now fire |
| Explicit `agentify test` | |

**Not hypothetical.** The first positive probe anyone ran fired **two** skills — `commit` and `check`.
Collision, live, on attempt one, on a seven-skill machine.

Re-test **only the affected neighbourhood**. Diff against `memory/tests/<skill>.md`:

```
fix-migrations   5/6 → 1/6     since: `deploy` (plugin) installed 2026-06-19
```

## What agentify may modify

| | |
|---|---|
| Files agentify generated (`<!-- @autogenerated -->`) | Propose; may clean up after itself, with consent |
| Files the user wrote | **Propose only.** Never auto-modify, at any threshold. |
| Files we cannot write (builtins, marketplace clones) | **`skillOverrides`** — suppression only, no repair. Say so. |
| **A skill classified state-triggered** | **Nothing. Never.** It was not validly tested. |

**Nothing is ever `rm`'d.** Move to `.agentify/attic/`, and record why in `memory/suppressions/`.

---

## Acceptance criteria

- [x] **Held-out split.** Fit on one half of the evidence, test on the other. **The rewriter never sees
      the test set.**
- [x] **`n` reported honestly** (`4/6, n=6`), with a sentence saying what that n can and cannot support.
- [x] **The delivery test runs in the cohort arm** with seeded `skillUsage` — a solo pass is not
      sufficient.
- [x] If the new skill would be demoted by the listing budget, **say so** and offer `skillOverrides`.
- [x] Nothing generated is offered until it passes.
- [x] Bounded retry (3), then a fallback that **names the downgrade** rather than dressing it as a fix.
- [x] **The fallback rate — and the generate-vs-hint ratio — are tracked and printed.**
- [x] Commands are not trigger-tested.
- [ ] Watchdog fires **on change**, re-tests only the affected neighbourhood, respects the quota caps.
      — Partial: `pulse.py` diffs the skill inventory and prints a one-line nudge to run
      `agentify test` when something new appears, but it does not itself diff
      `memory/tests/<skill>.md` to identify or re-test the specific affected neighbourhood.
- [x] **A state-triggered skill is never modified.** Test it.
- [x] Everything written to `memory/` with its reason.
- [x] Nothing is `rm`'d. — There is no delete path for skills at all today; nothing to violate this
      on.

*(Not a checked criterion here, but referenced throughout this plan as the zero-cost alternative to
probing: **deploy-and-watch is absent** — see [Plan 3](03-trigger-test.md)'s unticked box. Rewrites
of already-dead skills still go back through the probe engine.)*

## The proof

Take one candidate through the whole pipeline and **narrate every step**: the evidence, the split, the
first description, whether it fired on the **held-out** half, the rewrite, whether *that* fired, and
what was ultimately delivered.

Then install it and check a week later: **did the user actually use it?**

If a skill tests 5/6 held-out and then never fires in real life, **the instrument does not
generalise** — which is exactly what [Plan 0](00-validity-experiment.md) exists to determine *before*
you build this. If Plan 0 said the sandbox predicts reality and this contradicts it, **the
contradiction is the finding.** Report it.

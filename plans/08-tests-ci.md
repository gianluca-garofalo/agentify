> **STATUS: EXECUTED 2026-07-19 — reconciled. Holds — 244 tests pass, `ruff check .` is clean,
> number-enforcement catches cited and uncited/bare numbers, there is no silent-green CI (the
> `|| true` was removed; a `build` + `twine check` job was added), and the pulse contract tests
> are hermetic.**

# Plan 8 — Tests & CI

**Depends on Plan 1.** Runs alongside everything.

## The lesson

There were 68 tests. They passed. Ruff was green. CI was green. And **every file the project generated
was in a format nothing reads**, written to a path nothing looks at.

The suite wasn't thin — 1.9:1 test-to-source is healthy. **It was aimed at the wrong thing:**

```python
paths = write_mdc_skills(tmpdir, skills)
assert paths[0].endswith(".mdc")     # asserts the bug
```

Every test verified that the code does what the code does. **None verified that what the code produces
is what its consumer reads.** A mirror cannot tell you your format is wrong.

**The bar for every test here:** *if the implementation were wrong in the way it was actually wrong,
would this test go red?* All 68 existing tests answer **no**.

> **A previous version of this file was left un-updated for a whole draft and ended up *mandating* the
> bugs the other plans had removed** — its acceptance criteria required testing a generated description
> against the very messages it was generated from. **This file must be updated whenever Plans 3–6
> change.** It is the file whose entire job is to prevent regression, and it regressed.

## Task 0 — Make the suite run

`pytest` **does not collect**: six `ModuleNotFoundError: No module named 'agentify'`.
`pip install -e ".[dev]"`. Nothing below matters until this passes.

---

## Task 1 — ★ Number-enforcement CI (the most important task in this plan)

**"Never state a number you have not measured" was broken in five consecutive drafts — including the
draft that added a rule about breaking it.** Prose vows have failed, repeatedly, and the failure rate is
not improving.

**A rule is not a rule until a machine can fail you for it.**

```
plans/measurements/
  README.md
  results.json            → the committed record: {script: {value, measured_at, corpus}}
  check_docs.py           → the CI gate — needs NO transcripts (see below)
  n_openers.py            → prints the count of opening user messages
  probe_wall_clock.py     → prints seconds for a positive probe
  fire_gap_median.py      → prints the median tool-call gap between message and fire
  skill_inventory.py      → prints counts by source
  listing_budget.py       → prints chars used vs budget, and budgetMode
  firing_modes.py         → per-skill firing-mode classification
```

Every number in **any `.md` in this repo** must:

1. be produced by a script in `plans/measurements/`, which prints it **and records it in
   `results.json`** (value, timestamp, corpus description),
2. be **cited beside the figure** — `40 openers ([n_openers.py](measurements/n_openers.py))` —
   in that exact machine-parseable pattern,
3. and **CI runs `check_docs.py`**, which parses every `.md` for the citation pattern and fails
   the build (exit 2) if a cited figure disagrees with `results.json`.

**Why CI checks `results.json` instead of re-running the scripts: CI has no `~/.claude`.** The
measurement scripts read this machine's transcripts; a GitHub runner has none, and a script that
"succeeds" on an empty corpus printing `0` is exactly the *"30 plugin skills"* failure again. So:
scripts are re-run **locally** (`make measure` refreshes `results.json`; a drifted figure then
fails `check_docs.py` before push), and CI additionally **smoke-runs every script against the
committed fixture corpus** (`tests/fixtures/corpus/`) so a script that broke or silently globbed
nothing fails loudly. Scripts must take a `--corpus PATH` argument for exactly this reason, and
must **fail, not print 0**, when the corpus is missing.

Numbers that would have gone red before shipping: *"~13 seconds"*, *"38 opening messages / ~4KB"*,
*"17 of 26"*, *"30 plugin skills"*, *"68 tests passed"*, *"eleven times in the last month"*.

Where a number genuinely cannot be scripted (a claim about the Claude Code binary), it carries an
explicit `<!-- unverifiable: <why> -->` marker, and **`check_docs.py` counts those against a
committed baseline and fails if the count grows.**

## Task 2 — Conformance (the Claude Code contract)

- Skills are **directories** containing `SKILL.md`. **Assert no file anywhere ends in `.mdc`** — assert
  the *absence*, so a regression goes red.
- Agents are `.claude/agents/<name>.md`; **no `type:` key**; **`skills:` is permitted** (a real Claude
  Code field — an earlier plan wrongly banned it).
- Every artifact delivered as a *command* sets `disable-model-invocation: true`.

## Task 3 — Census correctness (an earlier draft miscounted by 4×)

- **Plugin enumeration comes from `enabledPlugins`, not a glob.** Fixture: 30 catalogued skills, **one**
  enabled. Assert **one plugin's skills**, not thirty. This bug shipped in three drafts.
- Both marketplace layouts. The stale `plugins/cache/` is not trusted.
- **Builtins** (in transcripts, no file) reported as not-auditable — neither hidden nor "fixable".
- **`fired-but-absent`** is a state, not a crash.
- **The lossy cwd mapping.** Fixture: `foo_bar` and `foo-bar` sanitize to the same directory. Assert
  correct attribution via `cwd` read from inside the records.
- **`attributionSkill` survives parsing** (`claude-code-log` drops it — pydantic `extra="ignore"`).
- **Attribution spans deduplicated.** Fixture: one invocation → 30 attributed records → assert **one**
  fire.
- **Slash-command detection does not grep for `/name`** — Claude Code expands the command into the skill
  body first. Fixture: an expanded body. Assert it's classified user-invoked, **and that a literal
  `/name` grep would have found nothing.**
- **`skillUsage` keys merged** (bare + namespaced); the two-project-skills-named-`check` collision does
  not double-count.

## Task 4 — ★ Firing-mode classification (the safety guardrail)

**This is the test that stands between the tool and actively harming a user.**

- Fixture: a skill that fires **~15 tool-calls after** an unrelated user message (i.e. `check`). Assert
  it is classified **state-triggered**.
- **Assert the trigger test REFUSES to probe it with a one-shot prompt.**
- **Assert no code path can rewrite the description of a state-triggered skill.** Run every fix/apply
  path against it. Byte-for-byte unchanged.
- Fixture: a skill that fires at d=0 → **prompt-triggered**, and it *is* probed.

## Task 5 — Sandbox integrity

Every claim the instrument makes rests on this.

- **Control arm is clean.** `CLAUDE_CONFIG_DIR=<temp>`, empty project ⇒ **no skill fires at all.** There
  is no `--skills` flag to fall back on; this is the only defence.
- **Credentials** copied (without it: `Not logged in`), `chmod 600`, **deleted on exit.**
- **★ `skillUsage` is seeded.** Fixture: a cohort arm. Assert the sandbox's `.claude.json` carries the
  real, key-merged usage. **Without it the cohort arm simulates the listing budget against all zeros —
  the exact effect it exists to measure.**
- **★ The sandbox does not poison itself.** Run the same probe twice in one config; assert the second
  run sees the **same** `skillUsage` as the first. (Claude Code writes usage back as probes run —
  verified. Fresh config per probe, or reset between.)
- **Probe order randomised**, and the seed recorded.

## Task 6 — The mirror guard

- **Probes are never generated from the description alone.** Fixture: a skill whose description says
  *"Database migration helper"* and whose body mentions Alembic. Assert the generated positives
  reference the **body's** content — or better, `memory/vocabulary/`.
- **The prompt-source tier is printed with every score.**
- Negatives tested. A skill that fires on everything is as broken as one that fires on nothing.
- Rewrites accepted **only on held-out strict improvement**.

## Task 6b — Passive first (quota is the exception)

- Fixture: a skill with organic fires in the transcript corpus. Assert the scheduler produces
  **zero probes** for it and its verdict is marked `passive`.
- Assert the dry-run output separates "answered from the corpus" from "will burn quota".
- **Deploy-and-watch is offered for a rewrite of a dead skill — and refused for a generated
  artifact.** Run the offer path against both fixtures; the generated one must get probes or
  nothing.

## Task 6c — The pulse contract

The pulse's entire value is a promise ("free, fast, one line, only when actionable"). Promises
get tests:

- **Silent when healthy.** Fixture: unchanged inventory, no new sessions ⇒ pulse prints
  **nothing** and exits 0.
- **One line when actionable.** Fixture: a plugin added since the snapshot ⇒ exactly one line,
  naming the affected skills and the command to run.
- **Never repeats.** Run pulse twice on the same fixture ⇒ the second run is silent (memory
  records the nudge was shown).
- **Never spends, never writes user files.** Assert no subprocess spawns `claude`, and the
  project tree outside `.agentify/` is byte-for-byte unchanged.
- **Fast.** A wall-clock assertion generous enough not to flake (< 2 s on the fixture corpus),
  because a slow SessionStart hook punishes every session.

## Task 7 — The closed loop

- **★ No generated skill is offered without passing its trigger test.**
- **★ The holdout is real.** Fixture: K motivating messages. Assert the description is fit on ⌊K/2⌋,
  tested on the rest, **and that the rewriter never receives the test half.**
  *(The previous version of this file asserted the opposite — it required the test set to be drawn from
  the generator's own evidence. That is the training-on-test bug. It must not come back.)*
- **The delivery test runs in the cohort arm**, not solo.
- Bounded retry (3), then the command fallback **with an explanation of the downgrade**.
- Fallback rate and **generate-vs-hint ratio** tracked.

## Task 8 — Memory

- `agentify memory lint` catches broken links, orphans, index drift, stale refs, duplicates,
  contradictions, **and missing provenance**.
- **`--fix` never auto-resolves a contradiction.**
- **★ A rejected proposal is never re-proposed.** Run `suggest` twice; assert the second run does not
  repeat the first run's rejected candidate.
- **`vocabulary/` entries carry their source message.** An unsourced memory is a fabrication waiting to
  happen — this project's own recurring sin.

## Task 9 — Invariants

1. **No silent green.** `Verifier()` with no checks ⇒ `configured=False`, `passed=False`. Parameterise:
   no checks, empty list, missing binary.
2. **No silent degradation.** No API credentials ⇒ an explicit error naming credentials. **Not** an empty
   result — indistinguishable from "working, nothing to report."
3. **User files never auto-modified.** Write a skill *without* `<!-- @autogenerated -->`; run every apply
   path; assert byte-for-byte unchanged.
4. **Nothing is `rm`'d.** Everything moves to `.agentify/attic/`.
5. **★ Secrets never reach a generated file or memory.** Plans 4 and 6 mine transcripts — which contain
   API keys and tokens — and propose files the user may commit. Fixture: a credential-shaped string.
   Assert it appears in **neither** the proposal **nor** `memory/vocabulary/`. **Get this wrong once and
   the project is over.**

## Task 10 — CI

- `pytest` and `ruff check .` — unit tests only. **Anything touching the real `claude` binary is
  `@pytest.mark.integration` and cannot run in CI** (no binary, no OAuth, no transcripts on a
  runner); the integration suite is a documented manual step before release.
- **The number-enforcement job** (Task 1): `check_docs.py` + the fixture-corpus smoke-run of every
  measurement script. Non-negotiable.
- **A deliberately crude tripwire:** run the writers into a scratch dir, then `grep` for `.mdc`, for
  `.claude/mcp.json`, and for any flat file directly under `.claude/skills/`. Fail on a hit. Its value
  is that it does **not** depend on the test suite's own assumptions being right — which is precisely
  what failed last time.
- Matrix Python 3.10 → 3.13.
- `agentify status --json --corpus tests/fixtures/corpus/` — the census run end-to-end on the
  fixture corpus (NOT the runner's nonexistent `~/.claude`); fail if it errors or if the output
  violates the `agentify.census/1` schema in [ARCHITECTURE.md](ARCHITECTURE.md).

---

## Acceptance criteria

- [x] `pytest` collects and passes.
- [x] **Every number in every `.md` comes from a script in `measurements/`, is cited beside it, and
      `check_docs.py` fails CI on disagreement with `results.json`.** Scripts take `--corpus`, fail
      loudly on a missing corpus, and are smoke-run in CI against the fixture corpus.
- [x] Conformance: no `.mdc` ever; `skills:` permitted on agents.
- [x] Census: enabled-vs-catalogued, both layouts, stale cache, builtins, fired-but-absent, lossy cwd,
      `attributionSkill` survives, spans deduped, no `/name` grep, `skillUsage` merged.
- [x] **Firing-mode classification tested — and a state-triggered skill provably cannot be rewritten.**
- [x] Sandbox: control clean, credentials handled, **`skillUsage` seeded**, **no self-poisoning**, order
      randomised.
- [x] Mirror guard; tier printed; negatives; held-out strict improvement.
- [x] **Passive first tested**: organic-fire fixture gets no probe. Deploy-and-watch is "refused for
      generated artifacts" only in the trivial sense that the feature does not exist yet for anyone
      (see [Plan 3](03-trigger-test.md)) — there is no test of it being *offered* for a dead-skill
      rewrite, because there is nothing to offer.
- [x] **Pulse contract tested**: silent when healthy, one line when actionable, never repeats,
      never spawns `claude`, never writes outside `.agentify/`, fast.
- [x] Closed loop: nothing offered untested; **holdout real, rewriter blind to the test set**; delivery
      in the cohort arm.
- [x] Memory: lint checks; rejected proposals never re-proposed; provenance required.
- [x] Invariants incl. **no secrets in output or memory**.
- [x] CI tripwire; 3.10–3.13 matrix.

## The bar

**If the implementation were wrong in the way it was actually wrong, would this test go red?**

Sixty-eight tests answered no. **And so did the previous version of this file.**

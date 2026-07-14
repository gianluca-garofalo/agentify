# measurements/

**Every number that appears in any `.md` in this repository must be produced by a script here.**

## Why this directory exists

"Never state a number you have not measured" was written as a rule in five consecutive plan drafts.
**It was broken in all five** — including the draft that added a rule about breaking it. And every
invented number flattered the argument it supported:

| Claimed | Actual |
|---|---|
| *"You've done this workflow eleven times"* | once |
| *"~13 seconds per probe — measured"* | 31–45 s (13 s was a *negative*-prompt run) |
| *"38 opening messages, about 4KB"* | 40 openers, ~14 KB |
| *"30 plugin skills"* | 29 were an uninstalled catalog |
| *"22 of 25 fires were user-invoked"* | the stated method finds ~1 |
| *"the budget does not drop skills"* | it does, ranked by decayed usage |
| *"68 tests passed"* | `pytest` does not collect |

**A rule is not a rule until a machine can fail you for it.**

## The contract

1. **One script per number.** It prints the value to stdout **and records it in `results.json`**
   (value, timestamp, one-line corpus description).
2. **Cite it beside the figure**, in this exact machine-parseable pattern:
   `40 openers ([n_openers.py](measurements/n_openers.py))`
3. **`check_docs.py` is the gate** — it parses every `.md` for the citation pattern and exits 2 on
   any disagreement with `results.json`. It needs **no transcripts**, so it runs in CI. The
   scripts themselves are refreshed **locally** (`make measure`) — CI has no `~/.claude`, and a
   measurement script "succeeding" against an empty corpus is the *"30 plugin skills"* failure
   again. CI smoke-runs each script against the committed fixture corpus
   (`tests/fixtures/corpus/`) so breakage still fails loudly. See [Plan 8, Task 1](../08-tests-ci.md).
4. **Unscriptable claims** — e.g. a fact about the Claude Code binary — carry an inline
   `<!-- unverifiable: <why> -->` marker. **`check_docs.py` counts them against a committed
   baseline and fails if the count grows.**

## Rules for the scripts

- **Deterministic**, or they state their seed.
- **Self-describing** — a header comment saying exactly what is being counted and what is excluded.
  "40 openers" means nothing without "after filtering compaction stubs, expanded skill bodies, and
  agentify's own sessions."
- **Take `--corpus PATH`** (default: the real `~/.claude/projects`), so CI can point them at the
  fixture corpus.
- **Fail loudly** when their input is missing. A script that silently prints `0` because it globbed the
  wrong directory is how *"30 plugin skills"* happened.
- **Exclude agentify's own sessions** from any transcript measurement. Otherwise the corpus contains our
  own analysis runs and every number drifts upward over time.

## Scripts to write

| Script | Prints | Used by |
|---|---|---|
| `n_openers.py` | count of genuine opening user messages, after filtering | [Plan 4](../04-suggest.md) |
| `probe_wall_clock.py` | seconds for a positive probe, **with kill-on-first-tool-call** | [Plan 3](../03-trigger-test.md) quota |
| `fire_gap_median.py` | median tool-call gap between a user message and a skill fire | [Plan 2](../02-census.md) classification, [Plan 3](../03-trigger-test.md) scenario model |
| `skill_inventory.py` | skills by source (project / user / plugin-enabled / builtin / fired-but-absent) | [Plan 2](../02-census.md) |
| `listing_budget.py` | listing chars vs budget, and the resulting `budgetMode` | [Plan 0](../00-validity-experiment.md) Experiment C |
| `firing_modes.py` | per skill: prompt-triggered / state-triggered / never / user-invoked | [Plan 2](../02-census.md) — **the safety guardrail** |

**Write these before you write the numbers that depend on them.** That ordering is the whole point.

> **STATUS: EXECUTED 2026-07-19 — reconciled. Holds. Decision tree, opener collection, synthetic
> filter, hint delivery into the `<!-- agentify:hints -->` block, memory routing, dedup, and
> secrets redaction (`detect-secrets`) are all implemented and tested. The LLM-call path runs
> through the user's `claude` binary at use time, same as every other model interaction in this
> tool — that is by design, not a gap.**

# Plan 4 — Suggest

**Depends on Plans 2 (census) and 6 (memory).** Estimated 4–6 days.

## This is a decision tree, not a generator

The correction that reshaped this plan came from a real result.

The suggester read the history and correctly found that the user repeatedly sets up isolated
worktrees so parallel agents don't collide. It then **noticed that `claude --worktree` already
exists** — which the plan's own author did not know — and identified the residual gap (creating a
named branch and opening a VSCode window there).

Detection worked. Deduplication worked. **But the right output was still not a skill.** The feature
exists. The right output is a **hint** that makes Claude reach for the thing that already works.

An earlier draft treated "already exists" as a *failure* of the suggester. It is not. **Finding a
real need that is already served is a success — the error was assuming the output had to be a new
file.**

## The tree

```
                 a recurring need, found in the user's own words
                                  │
              ┌───────────────────┼───────────────────┬─────────────────┐
              ▼                   ▼                   ▼                 ▼
        nothing serves it    served NATIVELY     served, but the    served, and
                             (CLI flag, builtin)  thing NEVER fires  they use it
              │                   │                   │                 │
              ▼                   ▼                   ▼                 ▼
        GENERATE              write a HINT        → route to the      do nothing
        a skill / command     not a skill           TRIGGER TEST      remember it
        / agent                                     (this is a
              │                   │                  DEAD SKILL)     stop looking
              ▼                   ▼                   │
        test it before      one line in CLAUDE.md     ▼
        delivering          or memory:            fix its
        (Plan 5)            "use `claude           description
                             --worktree <n>`       (Plan 3)
                             for isolated
                             parallel work"
```

**Note the third branch.** A need that is *already served by something that never fires* **is a dead
skill.** The suggester and the fixer turn out to be the same machine — and that loop only became
visible once we stopped assuming the answer was always "generate."

**The second branch is usually the cheapest and best answer.** A hint costs one line, adds no file
competing for the skill listing, and points at something that already works and is maintained by
someone else.

**How a hint is delivered** is pinned in [ARCHITECTURE.md](ARCHITECTURE.md) (decision 5), because
the naive reading — "write it to memory" — does nothing: **Claude never reads `.agentify/`.** A
hint is a proposed one-line edit to `CLAUDE.md` (project, or `~/.claude/CLAUDE.md` if the need is
global) inside the `<!-- agentify:hints -->` block the tool owns. Shown as a diff, applied only on
consent, recorded in `memory/decisions/`. Outside that block, agentify never touches `CLAUDE.md`.

**Know what `/insights` already does.** Claude Code natively analyses the last 30 days of sessions
and suggests skills, hooks, and MCP servers — locally and free. The suggester must (a) have it in
the inventory so it is never proposed as a gap, and (b) position itself honestly: agentify's edge
is not *finding* the need, it is the decision tree (hint-over-generate), the dedup against memory,
and that anything generated is **tested before delivery** ([Plan 5](05-closed-loop.md)) — none of
which `/insights` does.

## The method — a prompt, not a pipeline

A reviewer built this in one bash command, in under a minute, and it worked. **Do not build a
detector.** An earlier draft mined n-grams over the tool-call stream; run for real it proposed
`/pkill-pgrep` and `/edit-read-edit`, and its motivating example occurred **zero times.** Deleted.

1. **Collect the opening user message of each session** (~40 on the development machine — see
   `measurements/`). Openers carry substantially higher signal density than the full message corpus:
   the small corpus is not just cheaper, **it is better.**

2. **Filter synthetics.** Most of the work, and it deserves a spec and a test fixture, not a clause.
   Exclude: compaction continuations, **expanded skill bodies** (a slash command arrives as the
   skill's full text), plugin notices, `<system-reminder>` blocks, `AskUserQuestion` answers, tool
   results echoed as user turns, IDE-selection attachments, `--append-system-prompt` injections.
   **And exclude agentify's own sessions** — a reviewer found their own task prompt sitting in the
   corpus, being read back in. Filter by `cwd`.

3. **One LLM call** — through `claude -p` on the user's OAuth token, like every other model
   interaction in this tool (see [ARCHITECTURE.md](ARCHITECTURE.md): no API key anywhere in 0.3).
   Ask for JSON out; parse with `strict=False`. Give it the filtered openers, plus **memory**
   ([Plan 6](06-memory.md)):
   - `inventory/` — native CLI flags, builtins, installed plugins → so it can route to *hint* rather
     than *generate*
   - `proposals/` — what has been rejected, **and why** → so it never repeats itself
   - the census firing data → so it can spot the "exists but never fires" branch

4. **Return few candidates, each with its evidence** — the real messages that motivated it. The
   evidence is not decoration: [Plan 5](05-closed-loop.md) **splits it into a fit-set and a held-out
   test-set**, and [Plan 3](03-trigger-test.md) uses it as ground truth. Collect *every* motivating
   message; a candidate with 3 is testable with n=1 after the split, and that must be **said out
   loud** rather than padded.

**Feed it the full inventory and it polices the rules itself.** It found `--worktree`, refused to
propose a rebase command (*"only one occurrence — once ≠ repeatedly"*), and skipped anything already
covered. It out-reasoned the plan.

## Everything routes through memory

| Write | When |
|---|---|
| `proposals/<name>.md`, accepted | The user said yes |
| `proposals/<name>.md`, **rejected + the reason** | Declined, duplicate, native, or failed its trigger test |
| `inventory/native-flags.md` | Whenever the census refreshes |
| `decisions/hint-use-native-<x>.md` | When the answer was a hint, not a skill |

**A rejected proposal is never proposed again.** Not "usually" — never. It is a testable property,
and [Plan 6](06-memory.md) tests it.

## The rules

- **Check the inventory first — including Claude Code's own native flags.** Without it the tool
  re-proposes features the CLI already ships. Not hypothetical; it happened.
- **Never write without consent.** Show the evidence. `y/N/edit`.
- **Don't nag.** Explicit `agentify suggest` only. One carve-out, defined in
  [ARCHITECTURE.md](ARCHITECTURE.md) decision 12: an *enabled* pulse may print a **one-line
  nudge** when ≥ threshold new sessions have accumulated since the last run ("enough new history
  for a suggest run — `agentify suggest`"). The pulse never runs the LLM call itself, and a nudge
  is never repeated in consecutive sessions.
- **Scan for secrets before writing anything.** Transcripts contain keys, tokens, customer names —
  and a proposed command is **a file you are asking the user to commit.** Redact via
  `memory/secrets.py` (detect-secrets — see [ARCHITECTURE.md](ARCHITECTURE.md) Appendix A), the
  one scanner every write path shares. **Test it.**
- **No unmeasured numbers**, in output or in this plan. Every earlier draft broke this.

## Acceptance criteria

- [x] **The decision tree is implemented**, not just a generator. All four branches.
- [x] The **hint** branch exists and is *preferred* whenever something native already serves the need.
- [x] Hints are delivered as consented edits to the `<!-- agentify:hints -->` block in `CLAUDE.md`
      — never silently, never anywhere Claude doesn't read.
- [x] `/insights` is in the inventory the suggester deduplicates against.
- [x] The **"exists but never fires"** branch routes to [Plan 3](03-trigger-test.md).
- [x] Openers only, not the full corpus.
- [x] The synthetic-message filter has a **spec and a test fixture**, and excludes agentify's own
      sessions.
- [x] One LLM call, given the census **and memory** (inventory + rejected proposals).
- [x] Candidates carry their exact motivating messages.
- [x] Every outcome — accepted, rejected, hinted, routed — is **written to memory with its reason.**
- [x] **A rejected proposal is never re-proposed.** Tested.
- [x] Secrets scanned and redacted. Tested.
- [x] No n-gram mining.

## The proof

Run it and **quote verbatim what it proposes, and which branch it took.**

The bar has already been met once: it found the worktree need, routed it to *"already exists
natively,"* and identified the residual gap. **Reproduce that, and confirm a second run does not
propose it again.**

The development corpus is thin — one user, ~44 sessions, largely one domain. **Do not conclude the
feature is dead from a single sparse corpus.** Report what it found, on how much data, and let that
be the finding. Memory is what makes this get better; there is no version of this feature that is
good on day one.

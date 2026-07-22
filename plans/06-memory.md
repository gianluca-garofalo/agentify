> **STATUS: EXECUTED 2026-07-19 — reconciled after rework. Holds. `detect-secrets` redaction is
> enforced at the write layer, vocabulary mining is real and wired (the "crown jewel"), all six
> directories have real producers, the linter gained stale-reference and contradiction checks, and
> `enable`/`disable` install a real `SessionStart` hook defaulting to LOCAL (non-committable) scope.**

# Plan 6 — Memory

**Depends on Plan 1.** Estimated 4–5 days. Build it early — everything downstream writes to it.

## Why this exists

Without memory, agentify has amnesia. Every run re-proposes the thing you rejected last week. Every
run re-derives what already exists. Every run forgets how you phrase things.

**Memory is what makes the loop a loop.** It is also what makes agentify get *better the longer you
use it* — thin corpus today, rich corpus in three months, and it never re-treads ground it has
already covered.

This is the answer to *"the corpus is too thin to judge the suggester."* It is thin **today**.

And memory is racing a clock the plans must respect: **transcripts expire** —
`cleanupPeriodDays` (default 30) deletes session files at startup ([Plan 2](02-census.md)
Part C). Vocabulary not mined within the window is gone. Memory is the only store that outlives
the TTL, which is the strongest argument for building this plan early and for the pulse
re-mining incrementally rather than waiting for explicit runs.

## The shape: local markdown, second-brain style, linted

Local by default (`.agentify/` is gitignored). One fact per file. Frontmatter. `[[wikilinks]]`. An
index. And — the part that keeps it from rotting — **a linter.**

Memory is **project-local**, and yes, that means machine-global facts (native flags, user-level
skills, vocabulary mined from all transcripts) are duplicated per project. Accepted for 0.3
([ARCHITECTURE.md](ARCHITECTURE.md) decision 1): they are caches, and a wrong cache is refreshed
by the next census. The entry frontmatter schema is pinned there too — `id`, `type`, `status`,
`created`, `updated`, and **`sources`** (provenance) — implement that schema, using
`python-frontmatter` for round-trip read/write.

```
.agentify/memory/
  MEMORY.md                          ← the index. One line per entry. Loaded first.

  proposals/
    worktree.md                      ← proposed, REJECTED, and why
    ship.md
  vocabulary/
    how-i-ask-for-commits.md         ← ★ the crown jewel
    how-i-ask-for-migrations.md
  inventory/
    native-flags.md                  ← so we never re-propose --worktree
    builtin-skills.md
  tests/
    check.md                         ← firing history, mode, verdicts
    commit.md
  decisions/
    why-check-is-not-tested.md       ← state-triggered; do not touch
```

### Entry format

```markdown
---
id: proposals/worktree
type: proposal
status: rejected
created: 2026-07-13
updated: 2026-07-14
---

# /worktree

The user repeatedly sets up isolated worktrees so parallel agents don't collide.
15 messages across 12 sessions.

**Outcome: REJECTED — already exists natively.**
`claude --worktree <name>` ships with the CLI. See [[inventory/native-flags]].

**Instead:** a hint was written so Claude reaches for the native flag.
See [[decisions/hint-use-native-worktree]].

**Do not propose again.** The need is real; the implementation is not needed.
```

## The six things it must remember

| Directory | What | Why it matters |
|---|---|---|
| **`proposals/`** | Every suggestion ever made — what, when, the evidence, the **outcome**, and the **reason** | Never propose `/worktree` twice. **Rejection reasons are training data for the next proposal.** |
| **`vocabulary/`** | **How the user actually phrases things**, mined from transcripts | **★ The single most valuable thing in the system.** It is what makes description-fixing possible, and it is the one thing no generic tool can ever know about *this* user. |
| **`inventory/`** | Native CLI flags, builtin skills, installed plugins — cached | So the [suggester](04-suggest.md) deduplicates *from memory* instead of rediscovering the world every run. Without this it re-proposes native features. |
| **`tests/`** | Per-skill firing history, mode (prompt / state / never), verdicts over time | A regression becomes a **diff**, not a vibe. And the firing-mode classification is the safety guardrail. |
| **`decisions/`** | Why we chose *not* to act. *"`check` is state-triggered — never test it with a one-shot prompt."* | **Negative knowledge is knowledge.** Without it, the next run re-derives the same conclusion — or worse, forgets and breaks a working skill. |
| **`suppressions/`** | What was turned off via `skillOverrides`, and why | So the user can read what the tool decided and disagree. |

**`vocabulary/` is the row to get right.** Everything else is bookkeeping; this is the asset.

## The linter — `agentify memory lint`

Markdown rots. Without a check, this becomes a folder of stale assertions — which is exactly the
failure this whole project exists to fix, reproduced inside our own tooling.

It must catch:

| Check | Why |
|---|---|
| **Broken `[[links]]`** | A dangling link is fine when it marks a note yet to be written; a link to a *deleted* note is rot. Distinguish them. |
| **Orphans** | An entry nothing links to and the index doesn't list is invisible. |
| **Index drift** | An entry not in `MEMORY.md`, or an index line pointing nowhere. |
| **Stale references** | An entry about a skill that no longer exists on disk. Mark it, don't delete it — `fired-but-absent` is real history. |
| **Duplicates** | Two proposals for the same thing. Merge them. |
| **Contradictions** | Two entries with opposite verdicts on the same subject. Surface both; make the human choose. |
| **Missing provenance** | A `proposal` with no evidence, a `vocabulary` entry with no source message. **An unsourced memory is a fabrication waiting to happen** — this project's own recurring sin. |

`--fix` for the mechanical ones (index drift, orphans). Everything else is **reported, never
auto-resolved.**

## Secrets

**Transcripts contain API keys, tokens, paths, customer names.** `vocabulary/` is *mined from
transcripts*, which means it is the highest-risk directory in the project.

Scan for high-entropy strings and credential shapes **before writing anything**. Test it. Memory is
local and gitignored by default, which limits the blast radius — but a user who later commits
`.agentify/` should not be handed a leak.

Implementation: `memory/secrets.py` wraps **`detect-secrets`** (Yelp — string-level `scan_line`
API, ~27 detectors including base64/hex entropy) plus a ~30-line redaction pass; see
[ARCHITECTURE.md](ARCHITECTURE.md) Appendix A for why hand-rolled regexes were rejected. Every
write path — vocabulary mining, proposals, generated skills — calls this one module.

## What reads it

- **[Suggest](04-suggest.md)** reads `proposals/` (don't repeat yourself), `inventory/` (don't
  propose what exists), `vocabulary/` (understand how they ask).
- **[Trigger test](03-trigger-test.md)** reads `vocabulary/` (**this is where its test prompts come
  from**) and `tests/` (regression diffs), and writes both.
- **[Closed loop](05-closed-loop.md)** reads and writes everything.
- **[Census](02-census.md)** writes `inventory/` and the firing-mode classification into `tests/`.

## Acceptance criteria

- [x] `.agentify/memory/` — markdown, frontmatter, `[[wikilinks]]`, a `MEMORY.md` index.
- [x] Local and gitignored **by default**; committing it is an explicit opt-in.
- [x] All six directories populated by their respective producers.
- [x] `agentify memory lint` catches broken links, orphans, index drift, stale refs, duplicates,
      contradictions, **and missing provenance**.
- [x] `--fix` handles only the mechanical checks. Contradictions are **never** auto-resolved.
- [x] **Secrets are scanned and redacted before any write.** Tested with a credential-shaped fixture.
- [x] A rejected proposal is **never** re-proposed. Test it: run `suggest` twice, assert the second
      run does not repeat the first run's rejected candidate.
- [x] `vocabulary/` entries carry their **source message** — no unsourced memories.
- [x] Every entry is human-readable. A user must be able to open the folder and understand what the
      tool believes about them.

## The proof

Run `suggest` twice. The second run must not re-propose what the first run's memory records as
rejected.

Then **read `vocabulary/` yourself.** Is it a fair description of how you talk? If it isn't, the
mining is wrong, and description-fixing — which is built entirely on it — is built on sand.

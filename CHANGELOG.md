# Changelog

All notable changes to this project are documented here.

## 0.3.0.dev0 (unreleased)

### What was broken (and is now fixed)

- **`.mdc` files were never loaded.** The old writer emitted Cursor-format `.mdc` files. Claude Code reads `.claude/skills/<name>/SKILL.md` — a directory format. All `.mdc` files were inert. The writer now writes the correct format.
- **`write_mcp_json` was writing to the wrong path.** Claude Code reads `.mcp.json` at the repo root, not `.claude/mcp.json`. The MCP server never connected.
- **The "pattern miner" was substring matching.** `learn/analyst.py` grepped run output for the literal strings `"pytest"` and `"ruff"` and emitted "workflow skills." Removed.
- **`verify()` returned a false green when unconfigured.** An empty `Verifier()` ran `true` and reported `passed=True`. It now fails closed (`configured=False, passed=False`).
- **CLAUDE.md claimed 9 skills and 4 agents loaded by Claude Code.** Claude Code loaded none of them. The file now states only what exists on disk.

### What was broken in the rebuilt census/memory/probe engine (and is now fixed)

A later review pass found the freshly-rebuilt engine underneath `status`/`test`/`memory` had its
own crop of silent bugs — same disease, new code:

- **Settings precedence was inverted.** User settings were winning over managed settings via a
  last-wins `.update()`; the managed settings file wasn't even being read. Precedence is now
  managed > local > project > user, and managed settings are read.
- **The firing-mode classifier's "state vs. prompt" test always passed.** A stray
  `or session_id == sid` made the gap-to-prior-user-message check always true, so every skill
  classified as prompt-triggered — a skill that actually fires from state (never validly
  testable by a prompt probe) would have been probed anyway. Fixed and covered by a
  synthetic-late-fire test.
- **Attribution deduplication existed but was never called**, so one skill firing once in a
  session could be counted multiple times in `status`'s fire counts. Now wired into collection.
- **`status`'s dev-session exclusion filtered out the project being censused**, zeroing a user's
  own fire counts when analyzing their own repo. Exclusion now only ever strips agentify's own
  dev sessions from a shared corpus, never the project under analysis.
- **`enumerate_native_flags` emitted parse garbage** (`--print)`, `-c,`) from `claude --help`.
  Now strips trailing punctuation and splits combined short/long flags correctly.
- **Secrets redaction was hand-rolled regex**, and nothing enforced it at the write layer.
  Rebuilt on top of `detect-secrets`, and `memory.store.write_entry` now scans and redacts every
  entry body (and extra metadata) before it touches disk — every producer is covered
  structurally, not by convention.
- **`run_pulse` read the real `~/.claude/skills` unconditionally**, making it impossible to test
  hermetically. It now accepts an injectable `user_skills_dir`.
- **`install_pulse_hook` / `uninstall_pulse_hook` didn't exist.** `agentify enable` / `disable`
  were stubs. They now install/remove a real `SessionStart` hook, scoped to project or user
  settings, idempotent, and never touching unrelated keys already in the file.
- **The trigger-test engine was scaffolding.** `agentify test` now actually launches
  `claude -p --output-format stream-json` in a fresh sandbox per probe, kills the process on the
  first tool call, and reports a real cohort collision matrix; dry-run classifies
  state/passive/probe-pool and never touches `claude` at all.
- **`status`, `test`, `list`, `enable`, `disable` were stubs in `main.py`** ("not implemented
  yet"). All are wired to the real implementations above.
- **`suggest` reported a fake success when `claude` was missing** (`"Analysis: 0 openers"`). It
  now exits 1 and prints `Analysis unavailable -- claude binary not found/failed: <reason>`.
- **The docs number-enforcement check only validated citations that already existed.** It now
  also flags an approximate number (`~N`) anywhere in the living docs that has no citation and no
  `<!-- unverifiable: reason -->` marker.

### What was broken in the second review pass (and is now fixed)

A second panel review found the engine still had load-bearing gaps between what the docs implied
and what actually ran. Fixed:

- **The closed loop had no CLI entry point.** `agentify.loop.run_closed_loop` was implemented and
  tested against a fake `claude`, but nothing wired it up. `agentify fix <skill>` now runs it end
  to end (generate → test → rewrite → deliver, bounded retries) and is reachable directly.
- **`agentify enable` defaulted to the committable `.claude/settings.json`.** ARCH decision 12
  says a committed `SessionStart` hook errors on a teammate's machine that doesn't have agentify
  installed. `enable`/`disable` now default to `--local` (`.claude/settings.local.json`);
  `--project`/`--user` still override explicitly.
- **`agentify test --new` only accepted a bare name and fabricated an empty stub for anything
  else**, so testing an uncommitted skill by path silently produced a description-less probe
  target that always read as broken. `--new` now reads the real `SKILL.md` at a given path
  (directory or file) and uses its actual frontmatter description and body.
- **Vocabulary mining didn't exist.** `agentify.memory.vocab.mine_vocabulary` now extracts real
  user phrasings from transcripts (with source session + message provenance) on every `agentify
  test` run, and probes are built from that vocabulary / organic openers / the skill body —
  never the skill's own name or description (the mirror guard). `inventory/` is now populated by
  `status`, `test`, `list`, and `fix`; `suppressions/` is now populated by `fix` when a delivery
  would be demoted by the listing budget.
- **`suggest --json` exited 0 offline while human mode exited 1.** Both modes now exit 1 when
  `claude` is missing or fails, with `offline: true` in the JSON body.

### What was removed

- MCP server (never connected)
- `plan`, `reflect`, `memory_save`, `memory_load`, `generate_claude_config`, `write_mcp_json` tools
- `Plan`, `Task`, `ExecutionResult` models (served deleted tools)
- Pattern miner (`learn/`)
- 9 builtin skills and 4 builtin agents (restatements of existing tools)
- `CLAUDE.md` generator (`claude/claudemd.py`)

### What was added

- Census: transcript parser, six-source skill/agent/plugin enumeration, real firing-mode
  classification, listing-budget ranking, `agentify status [--json] [--team]`
- Memory: local markdown store with frontmatter, wikilinks, linting, and `detect-secrets`-based
  redaction enforced at the write layer
- Suggest: decision tree (generate/hint/test/nothing), opener collection, memory dedup, honest
  offline signal
- Trigger test: real cohort/solo scheduling, sandbox probes against a live `claude`, collision
  matrix, diagnosis (`agentify test`)
- Closed loop (`agentify.loop`): held-out split, delivery gate that actually re-tests firing,
  bounded retry, `/command` fallback recommendation on exhaustion, `fallback_rate`/
  `generate_vs_hint` reporting, and a `skillOverrides` suppression suggestion on listing-budget
  demotion — wired to `agentify fix <skill>`
- Vocabulary mining (`agentify.memory.vocab`): real user phrasings mined from transcripts with
  provenance, wired into `agentify test` and consumed by probe building (the mirror guard)
- Memory producers for `inventory/` (`status`/`test`/`list`/`fix`) and `suppressions/` (`fix`) —
  all six memory categories now have a real writer
- Pulse: watchdog diff, one-line `SessionStart` hook, `agentify enable`/`disable`/`pulse`,
  defaulting to the non-committable local settings scope
- Documentation: README, CLI.md, MEMORY.md, MIGRATION.md

### Known gaps in this release

- **Plan 0's validity experiment remains blocked.** There is no validated headless-firing
  measurement and no `probe-flags.md`/`probe-model.md` verdict on this machine — every probe
  score is an upper bound, not a confirmed firing rate. See "Known ecosystem risk" in
  `plans/ARCHITECTURE.md`.
- **No deploy-and-watch path.** Rewrites of an already-dead skill are meant to be validatable by
  applying with consent and scoring on real usage over time instead of spending a probe; that
  path isn't implemented, so every rewrite goes back through the probe engine.
- **No probe checkpoint/resume.** An interrupted live `test`/`fix` run starts over.
- **Cohort scheduling is `O(skills)`, not `O(prompts)`.** It still produces the full collision
  matrix, just at a higher probe cost than the leaner design described in the architecture doc.
- A live `agentify test` run does not yet distinguish "the `claude` binary is missing or failing"
  from "the skill genuinely never fires" — both currently read as a broken-description verdict.
  `suggest` does make this distinction; `test` doesn't yet.
- Claude Code's own compiled-in (builtin) skills have no file surface and still cannot be
  enumerated, counted, or fixed — only flagged as `fired-but-absent` when a transcript attributes
  a fire to them.

## 0.2.x (archived, unreleased)

The 0.2 codebase described code that never worked and was never released. It is preserved at the `v0.2-archive` tag and `archive/v0.2` branch.

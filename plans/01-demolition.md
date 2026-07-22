> **STATUS: EXECUTED 2026-07-19 — reconciled. Holds, verified against the current codebase (and by
> an Opus panel review): no MCP server, no `.mdc` anywhere, `mcp/`/`learn/`/`memory.py`/`claudemd.py`
> gone, builtins return `[]`.**

# Plan 1 — Demolition

**Hard prerequisite.** Every claim here has been verified against Claude Code 2.1.202 and the
actual source. Estimated 2–3 days.

---

## Task 0 — Make the test suite run

`pytest` currently **does not collect**: six `ModuleNotFoundError: No module named 'agentify'`.
The package isn't installed in the venv and `mcp` isn't present.

```bash
pip install -e ".[dev]"
```

Do this first, or you are working blind. Plan 7's premise ("68 tests passed") is not currently
reproducible.

## Task 1 — Delete the MCP server

`src/agentify/mcp/` and `tests/test_mcp.py`.

It has almost certainly never worked. A Claude Code session in this repo does not connect to it —
because `write_mcp_json` writes to `.claude/mcp.json`, and Claude Code reads **`.mcp.json` at the
repo root**. Read the file once before deleting: `@app.list_tools()` returns a `ListToolsResult`
where the SDK expects `list[Tool]`; `@app.call_tool()` returns a `CallToolResult` where it expects
`list[TextContent]`; `ReadResourceResult` is built with `content=` where the field is `contents=`.
128 lines no test ever exercised over a real transport.

The deeper reason it goes: **every tool it exposes only runs if the model chooses to call it.**
agentify's job is to observe and test — neither of which can depend on the subject's cooperation.

## Task 2 — Delete the five dead tools

`plan`, `reflect`, `memory_save`, `memory_load`, `generate_claude_config`, and `write_mcp_json`.

For the record, so nobody rebuilds them:

- **`plan`** returned `f"Analyze {goal}\nImplement {goal}\nVerify {goal}"` — a hardcoded template.
  It also poisoned `learn`: the template got checkpointed, and the miner read it back out as a
  "discovered workflow."
- **`reflect`** appended the constant string `"review the error, fix the root cause, and retry"`.
- **`memory_load`** ignored its `query` argument entirely
  ([memory.py:55-62](../src/agentify/memory.py#L55-L62)) and returned the latest checkpoint
  regardless of what was asked.
- **`generate_claude_config`** — superseded by `/init` with `CLAUDE_CODE_NEW_INIT=1`.

Also delete `src/agentify/memory.py` and the `Checkpoint` model — and with them
`tests/test_memory.py`. Plan 2 reads Claude Code's own transcripts instead of asking the model to
record anything.

Trim `models.py` to match: `Plan`, `Task`, and `ExecutionResult` exist only to serve the deleted
tools — delete them and their tests in `tests/test_models.py`. `VerificationResult` stays (Task 7
reshapes it).

And delete `src/agentify/claude/claudemd.py` with its `generate_claude_md` template — the
`CLAUDE.md` generator is what produced the load-bearing fiction ("This project defines 9 skills")
in the first place. Task 8 rewrites `CLAUDE.md` by hand; nothing regenerates it.

`examples/basic_usage.py` imports `agentify.mcp.tools` — it stops parsing the moment this task
lands, so it is deleted **here**, not in Plan 7 (whose inventory previously owned it).

## Task 3 — Delete the substring "pattern miner"

`src/agentify/learn/analyst.py` and `tests/test_learn.py`.

It greps run output for the literal strings `"pytest"` and `"ruff"`
([analyst.py:112-115](../src/agentify/learn/analyst.py#L112-L115)) and emits a "workflow skill"
whose body is a list of task descriptions that already happened. The README calls this a "dynamic
pattern miner."

## Task 4 — Delete the 9 builtin skills and 4 builtin agents

`builtin_skill_definitions()` and `builtin_agent_definitions()` return `[]`.

Read them first ([skill.py:16-89](../src/agentify/claude/skill.py#L16-L89),
[agent.py:23-72](../src/agentify/claude/agent.py#L23-L72)) so you can confirm the judgement. The
nine skills are `filesystem-read`, `filesystem-write`, `filesystem-list`, `shell-run`,
`llm-complete`, `plan-inspect`, `code-generate`, `verify-checks`, `reflect-analysis` — every one a
prose restatement of a tool Claude Code already has. The four agents are the same.

It would be absurd to build a dead-skill detector on top of nine dead skills.

**The writers stay.** Plans 4 and 5 need them. Only the hardcoded content goes.

---

## Task 5 — Fix the skill writer

**File:** [`src/agentify/claude/skill.py`](../src/agentify/claude/skill.py)

It writes `.claude/skills/<name>.mdc` — a flat file with **Cursor's** extension. Claude Code reads
none of it. Proven: a Claude Code session in this repo loads **zero** of the nine skills, while
`CLAUDE.md` announces that nine exist.

A Claude Code skill is a **directory**:

```
.claude/skills/
  ship/
    SKILL.md
```

**Frontmatter facts** — verified, and note they correct two errors in earlier drafts:

- **All fields are optional.** Only `description` is recommended.
- **The directory name sets the `/command`**, not `name:`. `name:` is a display label defaulting
  to the directory name.
- `when_to_use` is a real field.
- `description` + `when_to_use` are subject to `skillListingMaxDescChars` (**default 1536**).
- **`disable-model-invocation: true` removes the skill from the startup listing entirely** while
  keeping it invocable by name. Verified by measurement.

`generate_mdc()` → `generate_skill_md()`. `write_mdc_skills()` → `write_skills()`: `mkdir -p
.claude/skills/<name>/`, write `SKILL.md` inside.

Keep the `<!-- @autogenerated -->` trailer. It is load-bearing: a human who edits a generated file
removes the marker, and the writer must then never touch it again.

## Task 6 — Fix the agent writer, and **keep `skills:`**

**File:** [`src/agentify/claude/agent.py`](../src/agentify/claude/agent.py)

Current frontmatter invents `type: agent`. That field does not exist — delete it.

**But `skills:` is real and documented**, and an earlier draft of this plan wrongly told you to
remove it. It preloads *full skill content* — not just the description — into the subagent's
context at startup. Keep it.

Real frontmatter: `name` and `description` required; `tools`, `disallowedTools`, `model`,
`permissionMode`, `maxTurns`, **`skills`**, `mcpServers`, `hooks`, `memory`, `background`,
`effort`, `isolation`, `color`, `initialPrompt` optional. The filename need not match `name`. The
body is the system prompt, second person.

Write `.claude/agents/<name>.md`.

## Task 7 — Fix the false green

**File:** [`src/agentify/verifier.py:15`](../src/agentify/verifier.py#L15)

```python
resolved = checks or ["true"]
```

An unconfigured `Verifier` runs the shell command `true`, which exits 0, so `verify()` returns
`passed=True`. Forever. No matter what the code does.

```python
class VerificationResult(BaseModel):
    passed: bool
    configured: bool = True      # False when there is nothing to run
    checks: list[CheckResult] = []
```

`configured=False` ⇒ `passed=False`, always. Test three ways: no checks, empty list, a check whose
binary is missing. All three must decline to claim success.

**Scope note.** The verifier is *not* a fitness function — that idea is dead (see
[README](README.md)). It survives as an ordinary utility. **Do not build toolchain autodetection
or LSP diagnostics for it.** That was ~80% of an earlier plan's effort, scoped for a purpose that
no longer exists.

---

## Task 8 — Clean this repo

1. Delete `.claude/skills/*.mdc`, `.claude/agents/*.mdc`, `.claude/mcp.json`. Thirteen inert files.
2. **Rewrite `CLAUDE.md` by hand.** It claims "This project defines 9 skills" — and this file **is**
   loaded into the model's context every session. It was the one artifact that always worked, and
   it was asserting a falsehood about the twelve that never did.
3. `.claude/skills/` and `.claude/agents/` stay **empty**. That is the honest state.

## Task 9 — pyproject and the CLI stub

- Remove the `mcp` dependency. `pydantic` stays. (Plans 4/6 later add exactly two:
  `detect-secrets` and `python-frontmatter` — see [ARCHITECTURE.md](ARCHITECTURE.md) Appendix A.
  Do not add them here; add them in the plan that first needs them.)
- Version → `0.3.0.dev0`; the description ("MCP-native autonomous software engineering framework")
  is wrong in all four words — replace with one true sentence, e.g. *"Tests whether your Claude
  Code skills actually fire, and fixes the ones that don't."*
- `main.py`: the `serve` and `generate` subcommands die with their implementations. Replace with
  the argparse skeleton from [ARCHITECTURE.md](ARCHITECTURE.md) (`status`, `test`, `suggest`,
  `memory`, `list`), each subcommand exiting 1 with *"not implemented yet — see plans/<n>"* until
  its plan lands. A CLI that names unbuilt features honestly beats an entry point that crashes.
- `tests/test_claude.py` currently asserts the `.mdc` bug (`assert paths[0].endswith(".mdc")`) —
  rewrite it against the fixed writers of Tasks 5 and 6.

---

## Acceptance criteria

- [x] `pytest` collects and runs (it does not today).
- [x] `src/agentify/mcp/`, `learn/`, `memory.py`, `claude/claudemd.py`,
      `examples/basic_usage.py` are gone, with their tests (`test_mcp.py`, `test_learn.py`,
      `test_memory.py`); `models.py` keeps only `VerificationResult` (+ what Task 7 adds).
- [x] `pyproject.toml`: no `mcp` dependency; version `0.3.0.dev0`; description no longer claims
      MCP. `agentify --help` shows the five real subcommands, each honest about being unbuilt.
- [x] `builtin_skill_definitions()` and `builtin_agent_definitions()` return `[]`.
- [x] `write_skills()` → `.claude/skills/<name>/SKILL.md` (a **directory**).
- [x] `write_agents()` → `.claude/agents/<name>.md`; no `type:`; **`skills:` retained**.
- [x] No code path emits `.mdc`. Assert the **absence**.
- [x] `Verifier()` with no checks ⇒ `configured=False`, `passed=False`.
- [x] This repo's `.claude/` has no `.mdc`; `CLAUDE.md` claims nothing false.
- [x] `ruff check .` clean.

## Report back

State which format claims you confirmed and which you found wrong. Earlier drafts of this plan
were wrong twice — on the `skills:` field and on `name:` being required. You have the installed
CLI. Where we disagree, the machine wins.

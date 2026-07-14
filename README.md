# agentify

**Tests whether your Claude Code skills actually fire, and fixes the ones that don't.**

You write a skill. Claude never opens it. The instructions are perfect and completely inert, and nothing tells you.

That's because Claude only reads a skill's **description** at startup, and opens the body if your request matches. If the description doesn't match how you actually talk, the skill is dead — silently, forever.

agentify **tests** whether your skills fire, **fixes** the descriptions that don't, **reads** your history to propose the tools you're missing — and **verifies those fire before it hands them to you.**

```mermaid
graph LR
    A[Read history] --> B[Suggest]
    B --> C[Test]
    C --> D[Fix]
    D --> E[Deliver]
    E --> F[Watch]
    F --> A
```

## Never ship a dead skill

Anything agentify generates is **tested before it is offered.** If it doesn't fire, the description is rewritten and tested again. Generated skills are never offered untested — that is the rule that distinguishes this from every generator in the space.

## Commands vs skills

- **Skills** are invoked by Claude when its description matches your request. They need to fire on their own.
- **Commands** (`/name`) are invoked by you by name. They always fire, but they aren't in the startup listing, so Claude can't remind you.

Different failure modes, different treatment.

## Quick start

### 1. Install and status

```bash
pip install git+https://github.com/gianluca-garofalo/agentify.git
agentify status
```

Says something true immediately, on your existing history, with no hooks and no API key.

### 2. The habit: test before commit

```bash
# Write a skill, then:
agentify test --new .claude/skills/ship/

# Does it fire? Does it collide with your other skills?
```

The pre-flight is the pytest of skills.

### 3. Enable the pulse (opt-in)

```bash
agentify enable
```

One line at session start when something changed, silence otherwise. Free, sub-second, never spends or writes.

## What it remembers

agentify keeps a local markdown memory (`.agentify/memory/`, gitignored by default):

- **Vocabulary**: how you actually phrase things, mined from transcripts
- **Proposals**: what was suggested, accepted, or rejected — and why
- **Tests**: per-skill firing history and verdicts
- **Decisions**: why we chose not to act (negative knowledge)

It gets better the longer you use it, and it never re-proposes what you rejected.

## Honest limits

- **The census counts. It does not prove any skill helps you.** We don't have that measurement and we don't claim it.
- **The trigger test is ~20 prompts, not a proof.** A real experiment with a small n.
- **Not everything is fixable.** ~17 skills are compiled into the Claude Code binary and have no file. Marketplace-clone plugin skills get overwritten on update.
- **Most skill firing is user-initiated.** Any tool claiming to measure "autonomous skill quality" from usage counts alone is measuring typing habits.

## Comparison

| | What it does | Use it instead when |
|---|---|---|
| **`/insights`** (built in, free, local) | Analyses your last 30 days of sessions; suggests skills, hooks, MCP servers | You want suggestions from your history. **Does not test whether anything fires, dedup against what you rejected, or remember.** |
| **`/doctor`** (built in, free, instant) | Claude Code's own diagnostics | You want a quick health check. |
| **`skillUsage` in `~/.claude.json`** | Claude Code already counts skill invocations | You just want counts. **We read this file — our contribution is the *denominator* (what never fired) and the *fix*.** |
| **skill-creator** (Anthropic) | Authors a skill with trigger evals | You're writing one skill by hand. Needs an `ANTHROPIC_API_KEY`; agentify probes on your existing OAuth login. |
| **crune / claude-insights** | Mine transcripts → generate skills | You want skills generated. They mine by frequency; neither checks whether what it wrote fires. |
| **agent-skills-lint** | Static frontmatter validation | You want format checking. A skill can pass every lint and never fire once. |
| **agentify** | Tests whether skills fire; fixes the ones that don't; proposes what's missing; verifies before delivering; remembers | You want to know that the tooling you have actually works. |

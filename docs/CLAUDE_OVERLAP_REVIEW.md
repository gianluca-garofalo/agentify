# Claude Code Overlap and Plugin Compatibility Review

This review analyzes **agentify**'s architecture and features against the standard and installable plugin system of **Claude Code** (as of v2.1.x+).
The purpose of this review is to identify:
1. **Redundant features** (where Claude Code now natively provides the capability).
2. **Opportunities for new features** (where agentify can extend its testing, validation, and optimization capabilities to Claude Code's first-class plugin primitives).
3. **Actionable Implementation Principles & Roadmap** to make agentify a next-generation testing and diagnostic framework for Claude Code plugins.

---

## 1. Feature Overlap & Redundancy Analysis

With the release and stabilization of Claude Code's first-class **Plugin and Marketplace System** in v2.1.x, several aspects of `agentify`'s hand-rolled logic can be streamlined or aligned with the official specifications.

### A. Settings Precedence and Scopes
* **Agentify Current Logic**: `agentify.census.inventory.enumerate_settings_files` manually parses `~/.claude/settings.json`, `.claude/settings.json`, `.claude/settings.local.json`, and `/Library/Application Support/ClaudeCode/managed-settings.json`.
* **Claude Code Native**: Claude Code supports four scopes: `user`, `project`, `local`, and `managed`.
* **Analysis**: Agentify's settings precedence resolution matches Claude Code's exactly. However, there is no direct CLI command in Claude Code to output the resolved configuration after merging. Thus, **Agentify's `enumerate_settings_files` remains a valuable diagnostic tool** to show users *why* certain settings or overrides win.

### B. Plugin Discovery and Metadata Parsing
* **Agentify Current Logic**: Scans `~/.claude/plugins/known_marketplaces.json` to find install locations, then crawls `skills/` and `plugins/` subfolders for `SKILL.md` or `COMMAND.md` files.
* **Claude Code Native**: Standardized plugin directories include `.claude-plugin/plugin.json` (metadata manifest), `skills/`, `commands/`, `agents/`, `hooks/`, `monitors/`, `themes/`, `.mcp.json`, and `.lsp.json`. It also loads `@skills-dir` folders automatically if they have `.claude-plugin/plugin.json`.
* **Analysis**: Agentify's `inventory.py` successfully parses basic skills, commands, and hooks. However, it currently misses newer component files like **LSP servers (`.lsp.json`)**, **background monitors (`monitors/monitors.json`)**, **themes (`themes/`)**, and **channel configurations**. Parsing these will make agentify's census and budget calculation completely comprehensive.

### C. Redundant Suggestions vs. `/insights`
* **Agentify Current Logic**: `agentify suggest` reads transcript history to propose new skills, commands, or CLAUDE.md hints.
* **Claude Code Native**: The built-in `/insights` command analyzes the last 30 days of session logs to suggest skills, hooks, and MCP servers.
* **Analysis**: While `/insights` provides high-level suggestions, it **lacks testing, verification, memory, and deduplication**. It cannot verify whether proposed suggestions actually work, nor does it track whether the user rejected a suggestion. Agentify's suggestion tool is a *gated loop* that ensures suggestions are testable and memorable, so it remains a key differentiator.

---

## 2. Core Architectural & Implementation Principles

To ensure extreme reliability and alignment with the codebase standards, any subsequent feature development must follow these strict engineering methodologies:

### A. Maximum Native Reuse Policy
Whenever there is an overlap in functionality between `agentify` and native `claude` CLI commands, **agentify must delegate directly to the native Claude Code toolchain** instead of reimplementing custom parsing/execution logic.
* **Manifest Validation**: Instead of maintaining a custom JSON validator for `plugin.json`, agentify must run `claude plugin validate --strict` via subprocess and parse its structured warnings and errors.
* **Subagent & Tool Invocation**: Rather than mocking subagent spawning, agentify must instruct the native `claude` executable to trigger the subagent natively inside the temporary test sandbox.
* **Diagnostic Verification**: Use `claude --debug` and native diagnostics output to assert correctness.

### B. Test-Driven Design (TDD)
No code modifications may be shipped without first declaring and writing verification tests.
1. Define clear, deterministic test cases inside `tests/` before writing any implementation code.
2. Ensure that code changes are directly verified by running the tests.
3. Validate that test failures correctly catch incorrect implementations (avoid false-positive greens).

### C. Independent Agent Review and Consensus Gates
To ensure rigorous validation of implementation steps, the workflow must leverage independent reviewers or secondary LLM reviewer prompts (using the model in a distinct, separate turn or secondary subprocess) to verify work.
* Prior to resolving a major roadmap step, the main agent must formulate a review request presenting the code diff, the test results, and compliance checks.
* A separate consensus gate (such as an automated linter, structured code-reviewer tool check, or model-based verification agent) must review the proposed changes and output a `#Correct#` consensus rating before the step is marked complete.

### D. Master-Plan & Ledger-Evidence Tracking
All decisions, changes, test runs, and verification steps must be logged in a dedicated markdown ledger (e.g., `plans/measurements/results.json` and execution markdown notes) to serve as durable, audit-proof evidence of correctness.
* Keep a structured ledger tracking all executed tests, coverage numbers, and validated features.
* The ledger serves as a single source of truth for the project's health and readiness.

---

## 3. New Feature & Integration Opportunities

The addition of subagents, hooks, MCP servers, Language Server Protocol (LSP) servers, and background monitors to Claude Code plugins creates a major opportunity for `agentify` to become the **comprehensive test suite (the "pytest" of Claude Code Plugins)**.

### A. Subagent Testing & Verification (Major Opportunity)
Claude Code now supports first-class **Subagents** (`agents/` directory) defined in Markdown with frontmatter containing `model`, `effort`, `maxTurns`, `disallowedTools`, and `skills`.
* **Opportunity**: Just like skills can be silently broken or never fire, a subagent can fail to trigger, load incorrect instructions, or invoke disallowed tools.
* **Proposed Feature**: Extend `agentify test` to support subagent trigger testing.
  - Probe whether Claude correctly spawns the subagent (via `@-mention` or automated context matching).
  - Verify that the subagent respects its `disallowedTools` and `maxTurns` constraints in the sandboxed test environment.
  - Assert that specific subagent system prompts are successfully loaded and applied.

### B. Plugin Manifest (`plugin.json`) Schema Validation
Claude Code ignores top-level fields in `plugin.json` that it doesn't recognize (warning-only), but type mismatches cause load failures.
* **Opportunity**: Integrate a static linter into `agentify memory lint` or `agentify test` to validate the plugin manifest schema and alert developers to syntax or type errors before publishing/installing.
* **Proposed Feature**: Create `agentify lint --plugin <path>` which runs `claude plugin validate --strict` under the hood or performs native JSON schema validation against the official `claude-code-plugin-manifest.json` schema.

### C. Mocking & Prompting `userConfig` Variables
Claude Code plugins can declare a `userConfig` schema in `plugin.json`. When the plugin is enabled, Claude Code prompts the user to input values, which are then stored securely (macOS Keychain or `.credentials.json`) or in `settings.json`.
* **Opportunity**: Any skill or hook that relies on `${user_config.KEY}` or `CLAUDE_PLUGIN_OPTION_<KEY>` environment variables will fail during head-to-head trigger testing if these are not populated.
* **Proposed Feature**: Extend `sandbox.py` to seed mock user configurations into the sandbox's settings and secure credentials map. Allow developers to supply a `.env.test` or a test configuration file to run automated trigger tests against authenticated or configured paths.

### D. Verification and Testing of Hook & Monitor Outputs
Plugins can declare event hooks (`hooks.json`) and background monitors (`monitors.json`) that emit stdout notifications to Claude.
* **Opportunity**: Developers have no automated way to verify that a hook script executes correctly on `PostToolUse` or `SessionStart`, or that a monitor successfully tails log files and formats output.
* **Proposed Feature**: Emulate hook-triggering events (like `PostToolUse` after a mock `Write` call) inside agentify's sandbox and capture hook execution success/failure and execution times.

---

## 4. Actionable Implementation Roadmap

Below is a phased, incremental plan to evolve agentify into the premier diagnostic and testing toolkit for Claude Code plugins.

### Phase 1: Comprehensive Census Expansion (Non-Breaking)
Enhance `agentify status` and `agentify list` to fully parse and report the entire spectrum of v2.1.x plugin components.
1. **Update `inventory.py`**:
   - Parse LSP configurations (`.lsp.json` or inline `lspServers` in `plugin.json`).
   - Parse background monitors (`monitors/monitors.json` or `experimental.monitors` in `plugin.json`).
   - Parse plugin themes (`themes/` or `experimental.themes`).
   - Parse user configurations (`userConfig` schema blocks).
2. **Update `report.py`**:
   - Render the newly discovered components in the CLI status output.
   - Include token cost estimations derived from these components.

### Phase 2: Sandbox & `userConfig` Mocking (Testing Foundation)
Support testing for plugins requiring user configurations.
1. **Update `sandbox.py`**:
   - Write a mechanism to inject mock `pluginConfigs` into the scratch project's `.claude/settings.json` or mock credential files.
   - Inject environment variables prefixed with `CLAUDE_PLUGIN_OPTION_` for the hook and monitor runners inside the sandbox.
2. **Add integration tests** to verify that a skill referencing `${user_config.KEY}` successfully resolves its placeholder during a trigger test.

### Phase 3: Subagent Probing and Verification
Add test-suite capabilities for specialized subagents.
1. **Extend `models.py` and `trigger.py`**:
   - Create a subagent probe structure (matching `SubagentStart` and `@-mention` patterns).
   - Randomize subagent prompts in the cohort test arm alongside skill probes.
2. **Parse Subagent Logs**:
   - Watch for `SubagentStart` and `SubagentStop` event notifications in `stream-json` during the live probe.
   - Report subagent invocation diagnostics: whether it was successfully spawned, whether it terminated on time, and if it stayed within tool constraints.

### Phase 4: Static Plugin Validation & Linting
Help plugin authors catch configuration errors before delivery.
1. **Implement `agentify lint` command**:
   - Validate `plugin.json` structure, JSON types, and path correctness (e.g., verifying relative paths start with `./`).
   - Warn on directory structure errors (e.g., placing `skills/` inside `.claude-plugin/` by mistake).
   - Ensure executable hook scripts have appropriate permissions (`chmod +x`).

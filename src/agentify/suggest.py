import json
import os
import re
import shlex
import subprocess
import sys

from agentify.memory.secrets import redact_text
from agentify.memory.store import list_entries, read_entry, write_entry
from agentify.transcripts import iter_transcripts


# The agentify source checkout itself (this repo). A6: never exclude the
# project actually under analysis -- only ever strip agentify's own
# dev-session noise out of a shared, machine-wide corpus.
_AGENTIFY_REPO_ROOT = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")
)


def dev_session_exclude_cwd(project_dir: str) -> str | None:
    if os.path.abspath(project_dir) == _AGENTIFY_REPO_ROOT:
        return None
    return _AGENTIFY_REPO_ROOT


SYNTHETIC_PATTERNS = [
    re.compile(r"^\s*$"),
    re.compile(r"(?i)^(yes|no|ok|okay|thanks|thank you|done|go ahead|continue)[.!]*$"),
    re.compile(r"(?i)^<system-reminder>"),
    re.compile(r"^\s*```"),
    re.compile(r"(?i)^(compaction|continuation)"),
    re.compile(r"(?i)use our /"),
    re.compile(r"(?i)apply the .* skill"),
]


def is_synthetic(text: str) -> bool:
    for pattern in SYNTHETIC_PATTERNS:
        if pattern.match(text.strip()):
            return True
    return False


def collect_openers(
    corpus_root: str, exclude_cwd: str | None = None, max_sessions: int = 200
) -> list[dict]:
    seen_sessions = set()
    openers = []
    for entry in iter_transcripts(corpus_root, exclude_cwd):
        sid = entry["session_id"]
        if sid in seen_sessions:
            continue
        if entry.get("role") != "user":
            continue
        content = (entry.get("content", "") or "").strip()
        if not content or is_synthetic(content):
            continue
        seen_sessions.add(sid)
        openers.append({
            "session_id": sid,
            "text": content[:500],
            "cwd": entry.get("cwd", ""),
            "timestamp": entry.get("timestamp", ""),
        })
        if len(openers) >= max_sessions:
            break
    return openers


def build_suggest_prompt(
    openers: list[dict],
    inventory_entries: list[dict],
    proposals: list[dict],
    census_json: str | None = None,
) -> str:
    prompt_parts = [
        "You are analyzing Claude Code session history. "
        "For each recurring pattern, decide what to do using this tree:",
        "",
        "1. Nothing serves it → propose GENERATING a skill/command/agent",
        "2. Already exists natively (CLI flag, builtin) → propose a HINT (one line in CLAUDE.md)",
        "3. Already exists but never fires → route to TRIGGER TEST (this is a dead skill)",
        "4. Already exists and is used → do nothing",
        "",
        "Return JSON: {\"candidates\": [{",
        "  \"pattern\": \"description of the recurring need\",",
        "  \"branch\": \"generate|hint|test|nothing\",",
        "  \"evidence\": [\"exact messages\"],",
        "  \"suggestion\": \"what to create or the hint text\"",
        "}]}",
        "",
        "---",
    ]
    if openers:
        prompt_parts.append(f"Opening messages from {len(openers)} sessions:")
        for o in openers[:30]:
            prompt_parts.append(f"- [{o['session_id']}] {o['text']}")
    if inventory_entries:
        prompt_parts.append("\nExisting inventory (CLI flags, builtins, plugins):")
        for entry in inventory_entries:
            body = (entry.get("body", "") or "")[:200]
            prompt_parts.append(f"- {entry['id']}: {body}")
    if proposals:
        prompt_parts.append("\nPreviously proposed (DO NOT re-propose):")
        for p in proposals[-10:]:
            status = p.get("status", "")
            body = (p.get("body", "") or "")[:200]
            prompt_parts.append(f"- {p['id']} [{status}]: {body}")
    return "\n".join(prompt_parts)


def run_suggest(
    corpus_root: str,
    project_dir: str,
    exclude_cwd: str | None = None,
    census_data: dict | None = None,
    interactive: bool = True,
    claude_bin: str = "claude",
) -> dict:
    """Run the suggester: collect openers, call LLM, record proposals."""
    openers = collect_openers(corpus_root, exclude_cwd)
    if not openers:
        return {
            "openers_count": 0, "proposals_count": 0, "candidates": [],
            "offline": False, "offline_reason": None,
        }

    memory_dir = os.path.join(project_dir, ".agentify", "memory")
    
    # Get rejected proposals from memory (don't re-propose)
    rejected_proposals = []
    if os.path.isdir(os.path.join(memory_dir, "proposals")):
        try:
            all_proposals = list_entries(project_dir, "proposal")
            rejected_proposals = [
                e for e in all_proposals
                if e.get("status") in ("rejected", "superseded")
            ]
        except Exception:
            pass
    
    # Build inventory context from memory if available
    inventory_entries = []
    if os.path.isdir(os.path.join(memory_dir, "inventory")):
        try:
            inventory_entries = list_entries(project_dir, "inventory")
        except Exception:
            pass
    
    # Add native/builtin info if provided
    if census_data:
        native = census_data.get("native", {})
        if native.get("flags") or native.get("slash_commands"):
            inventory_entries.append({
                "id": "native-cli",
                "body": f"Native flags: {', '.join(native.get('flags', [])[:5])}; "
                        f"Slash commands: {', '.join(native.get('slash_commands', [])[:5])}",
            })
    
    # Build the prompt
    prompt = build_suggest_prompt(
        openers,
        inventory_entries,
        rejected_proposals,
        census_json=json.dumps(census_data) if census_data else None,
    )
    
    # Call the LLM
    candidates = []
    result_text, offline_reason = _call_claude_suggest(prompt, claude_bin=claude_bin)
    if result_text:
        # Parse line-delimited stream-json
        text_parts = []
        for line in result_text.splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                if isinstance(event, dict):
                    if event.get("type") == "text" and "text" in event:
                        text_parts.append(event["text"])
                    elif "completion" in event:
                        text_parts.append(event["completion"])
            except json.JSONDecodeError:
                pass

        reconstructed_text = "".join(text_parts) if text_parts else result_text
        try:
            # Try to parse as JSON
            result_json = json.loads(reconstructed_text)
            candidates = result_json.get("candidates", [])
        except json.JSONDecodeError:
            # Try to extract JSON from text
            match = re.search(r'\{.*"candidates".*\}', reconstructed_text, re.DOTALL)
            if match:
                try:
                    result_json = json.loads(match.group(0))
                    candidates = result_json.get("candidates", [])
                except json.JSONDecodeError:
                    pass
    elif offline_reason and os.environ.get("VERBOSE"):
        print(f"Error calling LLM: {offline_reason}", file=sys.stderr)

    # Record proposals to memory
    for candidate in candidates:
        try:
            branch = candidate.get("branch", "")
            pattern = candidate.get("pattern", "")
            suggestion = candidate.get("suggestion", "")
            evidence = candidate.get("evidence", [])

            # Handle hint branch - write to CLAUDE.md
            if branch == "hint":
                # Conforming to Rule 5: show diff / hint and require consent
                should_write = True
                if interactive:
                    print("\nProposed hint for CLAUDE.md:")
                    print(f"  Pattern: {pattern}")
                    print(f"  Hint: {suggestion}")
                    response = input("Write this hint to CLAUDE.md? (y/N): ").strip().lower()
                    should_write = response in ("y", "yes")
                else:
                    # Non-interactive mode does not modify files silently
                    should_write = False

                if should_write:
                    success = write_hint_to_claude_md(project_dir, suggestion)
                    if success:
                        # Record as a decision, not a proposal
                        record_hint_decision(
                            project_dir,
                            pattern=pattern,
                            hint=suggestion,
                            evidence=evidence,
                        )
                        # Don't record as a proposal
                        continue
            else:
                # Never re-propose something already decided on: a rejected
                # or superseded proposal for the same pattern stays closed.
                slug = _slugify(pattern[:40])
                existing = read_entry(project_dir, f"proposals/{slug}")
                if existing and existing.get("status") in ("rejected", "superseded"):
                    continue

            # Record other branches as proposals
            record_proposal(
                project_dir,
                pattern=pattern,
                branch=branch,
                evidence=evidence,
                suggestion=suggestion,
                status="open",
            )
        except Exception:
            pass

    return {
        "openers_count": len(openers),
        "proposals_count": len(rejected_proposals),
        "candidates": candidates,
        "offline": offline_reason is not None,
        "offline_reason": offline_reason,
    }


def _call_claude_suggest(
    prompt: str, claude_bin: str = "claude"
) -> tuple[str | None, str | None]:
    """Call claude -p with the suggestion prompt.

    Returns (stdout, None) on success, or (None, reason) when the binary
    is absent or the call fails -- callers must surface `reason`, never
    silently treat it as zero candidates.
    """
    cmd = [*shlex.split(claude_bin), "-p", "--output-format", "stream-json", prompt]
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except FileNotFoundError:
        return None, f"claude binary not found: {claude_bin}"
    except subprocess.SubprocessError as e:
        return None, f"claude invocation failed: {e}"
    if result.returncode != 0:
        return None, f"claude exited {result.returncode}: {(result.stderr or '').strip()[:200]}"
    return result.stdout, None


def record_proposal(
    project_dir: str,
    pattern: str,
    branch: str,
    evidence: list[str],
    suggestion: str,
    status: str = "open",
) -> str:
    entry_id = f"proposals/{_slugify(pattern[:40])}"
    sources = [{"session": "", "line": 0}]
    body = f"""# {pattern}

**Branch: {branch}**

{len(evidence)} messages across sessions.

**Suggestion:** {suggestion}

**Outcome:** {status}
"""
    if evidence:
        body += "\n**Evidence:**\n" + "\n".join(f"- {e}" for e in evidence[:5])
    redacted = redact_text(body)
    return write_entry(
        project_dir, entry_id, "proposal", redacted,
        status=status, sources=sources,
    )


def record_hint_decision(
    project_dir: str,
    pattern: str,
    hint: str,
    evidence: list[str],
) -> str:
    """Record a hint decision in memory."""
    entry_id = f"decisions/hint-{_slugify(pattern[:30])}"
    sources = [{"session": "", "line": 0}]
    body = f"""# Hint: {pattern}

**What:** {hint}

**Pattern:** Found in {len(evidence)} messages.

**Reason:** This capability already exists in Claude Code natively.

**Action:** Hint written to CLAUDE.md hints block.
"""
    if evidence:
        body += "\n**Evidence:**\n" + "\n".join(f"- {e}" for e in evidence[:3])
    redacted = redact_text(body)
    return write_entry(
        project_dir, entry_id, "decision", redacted,
        status="accepted", sources=sources,
    )


def _slugify(text: str) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_]+", "-", s)
    return s[:60]


def write_hint_to_claude_md(project_dir: str, hint_text: str) -> bool:
    """
    Write a hint to the <!-- agentify:hints --> block in CLAUDE.md.
    Returns True if successful.
    """
    claude_md_path = os.path.join(project_dir, "CLAUDE.md")
    
    # Check if CLAUDE.md exists
    if not os.path.exists(claude_md_path):
        # Create one with the hints block
        content = f"""# {os.path.basename(project_dir)}

<!-- agentify:hints -->
{hint_text}
<!-- end agentify:hints -->
"""
        try:
            with open(claude_md_path, "w") as f:
                f.write(content)
            return True
        except OSError:
            return False
    
    # Read existing file
    try:
        with open(claude_md_path, "r") as f:
            content = f.read()
    except OSError:
        return False
    
    # Check if hints block exists
    if "<!-- agentify:hints -->" not in content:
        # Add the hints block after the first heading or at the end
        match = re.search(r"^(# .*?)$", content, re.MULTILINE)
        if match:
            # Insert after first heading
            insert_pos = match.end()
            content = (
                content[:insert_pos] +
                f"\n\n<!-- agentify:hints -->\n{hint_text}\n<!-- end agentify:hints -->\n" +
                content[insert_pos:]
            )
        else:
            # Append at end
            content += f"\n\n<!-- agentify:hints -->\n{hint_text}\n<!-- end agentify:hints -->\n"
    else:
        # Insert before <!-- end agentify:hints -->
        pattern = r"(<!-- agentify:hints -->)(.*?)(<!-- end agentify:hints -->)"
        match = re.search(pattern, content, re.DOTALL)
        if match:
            existing_hints = match.group(2).strip()
            if hint_text not in existing_hints:
                # Add the hint (avoiding duplicates)
                new_hints = existing_hints + f"\n{hint_text}" if existing_hints else hint_text
                content = re.sub(
                    pattern,
                    f"\\1\n{new_hints}\n\\3",
                    content,
                    flags=re.DOTALL
                )
            else:
                # Hint already exists
                return False
        else:
            return False
    
    # Write back
    try:
        with open(claude_md_path, "w") as f:
            f.write(content)
        return True
    except OSError:
        return False


def suggest_main(
    corpus_root: str,
    project_dir: str,
    json_output: bool = False,
) -> dict:
    from agentify.census.inventory import enumerate_native_flags

    census_data = {"native": enumerate_native_flags()}

    return run_suggest(
        corpus_root,
        project_dir,
        exclude_cwd=dev_session_exclude_cwd(project_dir),
        census_data=census_data,
        interactive=not json_output,
        claude_bin=os.environ.get("AGENTIFY_CLAUDE_BIN", "claude"),
    )

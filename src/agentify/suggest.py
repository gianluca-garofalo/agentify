import os
import re

from agentify.memory.secrets import redact_text
from agentify.memory.store import list_entries, write_entry
from agentify.transcripts import iter_transcripts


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
    memory_dir: str,
    exclude_cwd: str | None = None,
) -> dict:
    openers = collect_openers(corpus_root, exclude_cwd)
    proposals = [
        e for e in (list_entries(memory_dir, "proposal") if os.path.isdir(
            os.path.join(memory_dir, "proposals")
        ) else [])
        if e.get("status") != "accepted"
    ]
    return {"openers_count": len(openers), "proposals_count": len(proposals)}


def record_proposal(
    memory_dir: str,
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
        memory_dir, entry_id, "proposal", redacted,
        status=status, sources=sources,
    )


def _slugify(text: str) -> str:
    s = text.lower().strip()
    s = re.sub(r"[^\w\s-]", "", s)
    s = re.sub(r"[\s_]+", "-", s)
    return s[:60]


def suggest_main(
    corpus_root: str,
    project_dir: str,
    json_output: bool = False,
) -> dict:
    memory_root = os.path.join(project_dir, ".agentify", "memory")
    result = run_suggest(corpus_root, memory_root, exclude_cwd=os.path.abspath(project_dir))
    return result

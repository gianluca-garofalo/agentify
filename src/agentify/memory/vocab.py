import re

from agentify.memory.secrets import redact_text
from agentify.memory.store import list_entries, write_vocabulary_entry


_MAX_PHRASING_LEN = 300
_MIN_PHRASING_LEN = 4


def _opener_skills(messages: list[dict], user_idx: int) -> list[str]:
    skills = []
    for msg in messages[user_idx + 1 :]:
        if msg.get("role") == "user":
            break
        for attr in msg.get("attributionSkills", []) or []:
            name = attr.get("skill") or attr.get("name") or ""
            if name and name not in skills:
                skills.append(name)
    return skills


def _slug(text: str, unique: int) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    slug = slug[:40] or "opener"
    return f"{slug}-{unique}"


def mine_vocabulary(sessions: list[dict], project_dir: str) -> list[str]:
    """Mine the user's real phrasings from transcript sessions.

    Extracts whole user message texts (session openers and follow-up
    requests) verbatim -- not n-gram or tool-call fragments -- and writes
    each unique phrasing to `vocabulary/` with provenance (source session id
    + message index). When a phrasing is immediately followed by a skill
    firing (attributionSkills on a later message before the next user
    turn), the entry is tagged with that skill so `load_vocabulary` can
    filter by skill; otherwise it's recorded as generic vocabulary.

    Returns the list of mined phrasings (secrets already redacted, since
    `write_vocabulary_entry` redacts at the write layer).
    """
    written = []
    seen = set()
    counter = 0
    for session in sessions:
        session_id = session.get("session_id", "")
        messages = session.get("messages", [])
        for idx, msg in enumerate(messages):
            if msg.get("role") != "user":
                continue
            text = (msg.get("content") or "").strip()
            if len(text) < _MIN_PHRASING_LEN or text in seen:
                continue
            seen.add(text)
            counter += 1
            skills = _opener_skills(messages, idx)
            sources = [
                {
                    "session": session_id,
                    "message": idx,
                    "timestamp": msg.get("timestamp", ""),
                }
            ]
            extra = {"skill": skills[0]} if skills else None
            phrasing = redact_text(text[:_MAX_PHRASING_LEN])
            write_vocabulary_entry(
                project_dir,
                _slug(text, counter),
                phrasing,
                sources=sources,
                extra=extra,
            )
            written.append(phrasing)
    return written


def load_vocabulary(project_dir: str, skill_name: str | None = None) -> list[str]:
    entries = list_entries(project_dir, entry_type="vocabulary")
    result = []
    for entry in entries:
        if skill_name is not None:
            if (entry.get("extra") or {}).get("skill") != skill_name:
                continue
        body = entry.get("body", "")
        if body:
            result.append(body)
    return result

import os
import re

from agentify.census.inventory import enumerate_project_skills, enumerate_user_skills
from agentify.memory.store import (
    ENTRY_TYPES,
    _memory_path,
    find_wikilinks,
    read_entry,
    rebuild_index,
)


_CONTRADICTORY_STATUSES = {"accepted", "rejected"}


def _current_skill_names(project_dir: str) -> set[str]:
    names = {s["name"] for s in enumerate_project_skills(project_dir)}
    names |= {s["name"] for s in enumerate_user_skills()}
    return names


def _subject_key(entry: dict) -> str:
    body = (entry.get("body") or "").strip()
    first_line = body.split("\n")[0] if body else ""
    return first_line.strip("# \t").lower()


def _find_stale_references(entries: list[dict], project_dir: str) -> list[str]:
    errors = []
    skill_names = _current_skill_names(project_dir)
    for entry in entries:
        skill = (entry.get("extra") or {}).get("skill")
        if skill and skill not in skill_names:
            errors.append(
                f"Stale reference in {entry['id']}: skill '{skill}' "
                "no longer exists (fired-but-absent)"
            )
    return errors


def _find_contradictions(entries: list[dict]) -> list[str]:
    errors = []
    grouped: dict[tuple[str, str], list[dict]] = {}
    for entry in entries:
        if entry.get("type") not in ("proposal", "decision"):
            continue
        status = entry.get("status") or ""
        if status not in _CONTRADICTORY_STATUSES:
            continue
        key = (entry["type"], _subject_key(entry))
        grouped.setdefault(key, []).append(entry)
    for (_, subject), group in grouped.items():
        statuses = {e["status"] for e in group}
        if _CONTRADICTORY_STATUSES <= statuses:
            ids = ", ".join(sorted(e["id"] for e in group))
            errors.append(
                f"Contradiction: entries disagree on '{subject}' ({ids})"
            )
    return errors


def lint(project_dir: str, fix: bool = False) -> list[str]:
    errors = []
    root = _memory_path(project_dir)
    if not os.path.isdir(root):
        return ["No memory directory found"]

    existing_ids = set()
    for subdir in set(ENTRY_TYPES.values()):
        subdir_path = os.path.join(root, subdir)
        if not os.path.isdir(subdir_path):
            continue
        for fname in os.listdir(subdir_path):
            if not fname.endswith(".md"):
                continue
            entry_id = f"{subdir}/{os.path.splitext(fname)[0]}"
            existing_ids.add(entry_id)

    index_path = os.path.join(root, "MEMORY.md")
    index_entries = set()
    if os.path.exists(index_path):
        with open(index_path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r"-\s*\[([^\]]+)\]", line.strip())
                if m:
                    index_entries.add(m.group(1))

    for eid in existing_ids:
        if eid not in index_entries:
            errors.append(f"Orphan (not in index): {eid}")

    for eid in index_entries:
        if eid not in existing_ids:
            errors.append(f"Index points to missing entry: {eid}")

    for eid in existing_ids:
        entry = read_entry(project_dir, eid)
        if not entry:
            continue
        body = entry.get("body", "") or ""
        links = find_wikilinks(body)
        for link in links:
            if link not in existing_ids:
                errors.append(f"Broken link [[{link}]] in {eid}")
        if entry.get("type") in ("proposal", "vocabulary"):
            sources = entry.get("sources", []) or []
            if not sources:
                errors.append(
                    f"Missing provenance in {eid} ({entry['type']})"
                )

    entry_by_type = {}
    for eid in existing_ids:
        entry = read_entry(project_dir, eid)
        if entry:
            t = entry.get("type", "unknown")
            entry_by_type.setdefault(t, []).append(entry)

    for t, entries in entry_by_type.items():
        seen = {}
        for e in entries:
            body = (e.get("body", "") or "").strip()
            if body in seen:
                errors.append(
                    f"Duplicate content in {e['id']} and {seen[body]}"
                )
            seen[body] = e["id"]

    all_entries = [e for entries in entry_by_type.values() for e in entries]
    errors.extend(_find_stale_references(all_entries, project_dir))
    errors.extend(_find_contradictions(all_entries))

    if fix:
        rebuild_index(project_dir)
        errors = [
            e
            for e in errors
            if "not in index" not in e and "points to missing" not in e
        ]

    return errors

import os
import re
from datetime import date

import frontmatter


MEMORY_ROOT = ".agentify/memory"

ENTRY_TYPES = {
    "proposal": "proposals",
    "vocabulary": "vocabulary",
    "inventory": "inventory",
    "test": "tests",
    "decision": "decisions",
    "suppression": "suppressions",
}

VALID_STATUSES = ["open", "accepted", "rejected", "superseded"]


def _memory_path(project_dir: str) -> str:
    return os.path.join(project_dir, MEMORY_ROOT)


def _entry_path(project_dir: str, entry_id: str) -> str:
    root = _memory_path(project_dir)
    return os.path.join(root, f"{entry_id}.md")


def ensure_dirs(project_dir: str) -> None:
    root = _memory_path(project_dir)
    for subdir in ENTRY_TYPES.values():
        os.makedirs(os.path.join(root, subdir), exist_ok=True)


def read_entry(project_dir: str, entry_id: str) -> dict | None:
    path = _entry_path(project_dir, entry_id)
    if not os.path.exists(path):
        return None
    try:
        post = frontmatter.load(path)
    except Exception:
        return None
    return {
        "id": entry_id,
        "type": post.metadata.get("type", ""),
        "status": post.metadata.get("status", ""),
        "created": post.metadata.get("created", ""),
        "updated": post.metadata.get("updated", ""),
        "sources": post.metadata.get("sources", []),
        "body": post.content.strip(),
    }


def write_entry(
    project_dir: str,
    entry_id: str,
    entry_type: str,
    body: str,
    status: str = "",
    sources: list | None = None,
    extra: dict | None = None,
) -> str:
    assert entry_type in ENTRY_TYPES, f"Invalid entry type: {entry_type}"
    assert not status or status in VALID_STATUSES, f"Invalid status: {status}"
    meta = {
        "id": entry_id,
        "type": entry_type,
    }
    if status:
        meta["status"] = status
    today = date.today().isoformat()
    meta["created"] = today
    meta["updated"] = today
    if sources:
        meta["sources"] = sources
    if extra:
        meta.update(extra)
    post = frontmatter.Post(body, **meta)
    path = _entry_path(project_dir, entry_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(frontmatter.dumps(post))
    return path


def rebuild_index(project_dir: str) -> str:
    root = _memory_path(project_dir)
    if not os.path.isdir(root):
        return ""
    lines = ["# Memory Index\n"]
    for subdir in set(ENTRY_TYPES.values()):
        subdir_path = os.path.join(root, subdir)
        if not os.path.isdir(subdir_path):
            continue
        for fname in sorted(os.listdir(subdir_path)):
            if not fname.endswith(".md"):
                continue
            entry_id = f"{subdir}/{os.path.splitext(fname)[0]}"
            path = os.path.join(subdir_path, fname)
            try:
                post = frontmatter.load(path)
            except Exception:
                continue
            summary = _summarize(post.content)
            lines.append(f"- [{entry_id}] {summary}")
    index_path = os.path.join(root, "MEMORY.md")
    with open(index_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    return index_path


def _summarize(body: str) -> str:
    first_line = body.strip().split("\n")[0]
    return first_line.strip("# \t")[:100] or "(empty)"


def find_wikilinks(body: str) -> list[str]:
    return re.findall(r"\[\[([^\]]+)\]\]", body)


def list_entries(project_dir: str, entry_type: str | None = None) -> list[dict]:
    result = []
    root = _memory_path(project_dir)
    if not os.path.isdir(root):
        return result
    subdirs = (
        [ENTRY_TYPES[entry_type]]
        if entry_type
        else set(ENTRY_TYPES.values())
    )
    for subdir in subdirs:
        subdir_path = os.path.join(root, subdir)
        if not os.path.isdir(subdir_path):
            continue
        for fname in sorted(os.listdir(subdir_path)):
            if not fname.endswith(".md"):
                continue
            entry_id = f"{subdir}/{os.path.splitext(fname)[0]}"
            entry = read_entry(project_dir, entry_id)
            if entry:
                result.append(entry)
    return result

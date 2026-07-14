import json
import os
from collections import defaultdict


def _find_transcript_files(corpus_root: str) -> list[str]:
    files = []
    if not os.path.isdir(corpus_root):
        return files
    for name in sorted(os.listdir(corpus_root)):
        path = os.path.join(corpus_root, name)
        if os.path.isfile(path) and name.endswith(".jsonl"):
            files.append(path)
        elif os.path.isdir(path):
            for fname in sorted(os.listdir(path)):
                if fname.endswith(".jsonl"):
                    files.append(os.path.join(path, fname))
    return files


def iter_transcripts(corpus_root: str, exclude_cwd: str | None = None):
    for path in _find_transcript_files(corpus_root):
        for entry in _parse_transcript_file(path, exclude_cwd):
            yield entry


def _parse_transcript_file(path: str, exclude_cwd: str | None = None):
    session_id = os.path.splitext(os.path.basename(path))[0]
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                record = json.loads(line, strict=False)
            except json.JSONDecodeError:
                continue
            cwd = record.get("cwd", "") or ""
            if exclude_cwd and cwd and exclude_cwd in cwd:
                continue
            yield {
                "session_id": session_id,
                "cwd": cwd,
                "timestamp": record.get("timestamp", ""),
                "type": record.get("type", ""),
                "content": record.get("content", "") or record.get("text", "") or "",
                "role": record.get("role", ""),
                "tool_calls": record.get("tool_calls", []) or [],
                "tool_results": record.get("tool_results", []) or [],
                "attributionSkills": record.get("attributionSkills", []) or [],
            }


def collect_attributions(
    corpus_root: str, exclude_cwd: str | None = None
) -> dict[str, list[dict]]:
    attr_sessions = defaultdict(list)
    for entry in iter_transcripts(corpus_root, exclude_cwd):
        for attr in entry.get("attributionSkills", []) or []:
            skill_name = attr.get("skill", "") or attr.get("name", "") or ""
            if not skill_name:
                continue
            attr_sessions[skill_name].append(
                {
                    "session_id": entry["session_id"],
                    "cwd": entry["cwd"],
                    "timestamp": entry.get("timestamp", ""),
                }
            )
    return dict(attr_sessions)


def _skill_attributions(corpus_root: str, exclude_cwd: str | None = None):
    for entry in iter_transcripts(corpus_root, exclude_cwd):
        for attr in entry.get("attributionSkills", []) or []:
            yield attr


def collect_sessions(corpus_root: str, exclude_cwd: str | None = None) -> list[dict]:
    sessions = {}
    for entry in iter_transcripts(corpus_root, exclude_cwd):
        sid = entry["session_id"]
        if sid not in sessions:
            sessions[sid] = {
                "session_id": sid,
                "cwd": entry["cwd"],
                "timestamp": entry.get("timestamp", ""),
                "messages": [],
            }
        sessions[sid]["messages"].append(entry)
    return list(sessions.values())


def deduplicate_spans(records: list[dict]) -> list[dict]:
    seen = set()
    result = []
    for r in records:
        key = (r.get("session_id", ""), r.get("timestamp", ""))
        if key not in seen:
            seen.add(key)
            result.append(r)
    return result


def get_coverage_window(corpus_root: str, exclude_cwd: str | None = None) -> dict:
    timestamps = []
    for entry in iter_transcripts(corpus_root, exclude_cwd):
        ts = entry.get("timestamp", "")
        if ts:
            timestamps.append(ts)
    if not timestamps:
        return {}
    try:
        from_ts = min(timestamps)[:10]
        to_ts = max(timestamps)[:10]
    except (ValueError, TypeError):
        return {}
    sessions = len(set(e["session_id"] for e in iter_transcripts(corpus_root, exclude_cwd)))
    return {"from": from_ts, "to": to_ts, "sessions": sessions}

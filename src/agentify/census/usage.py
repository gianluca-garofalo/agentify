import json
import os
from collections import defaultdict


def load_skill_usage(user_claude_json: str | None = None) -> dict:
    path = user_claude_json or os.path.expanduser("~/.claude.json")
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}
    return data.get("skillUsage", {}) or {}


def merge_skill_usage(
    raw_usage: dict, enabled_skill_names: list[str]
) -> dict[str, dict]:
    merged = {}
    bare_keys: list[tuple[str, dict]] = []
    namespaced: dict[str, list[tuple[str, dict]]] = defaultdict(list)

    for key, value in raw_usage.items():
        if ":" in key:
            ns, name = key.split(":", 1)
            namespaced[name].append((key, value))
        else:
            bare_keys.append((key, value))

    for name, entries in namespaced.items():
        total_count = 0
        max_ts = ""
        for _, entry in entries:
            total_count += entry.get("usageCount", 0) or 0
            ts = entry.get("lastUsedAt", "") or ""
            if ts > max_ts:
                max_ts = ts
        merged[name] = {"usageCount": total_count, "lastUsedAt": max_ts}

    for key, value in bare_keys:
        tail_matches = [n for n in enabled_skill_names if n == key]
        if len(tail_matches) == 1:
            tname = tail_matches[0]
            existing = merged.get(tname, {"usageCount": 0, "lastUsedAt": ""})
            merged[tname] = {
                "usageCount": existing["usageCount"] + (value.get("usageCount", 0) or 0),
                "lastUsedAt": max(
                    existing.get("lastUsedAt", "") or "",
                    value.get("lastUsedAt", "") or "",
                ),
            }
        else:
            merged[key] = {
                "usageCount": value.get("usageCount", 0) or 0,
                "lastUsedAt": value.get("lastUsedAt", "") or "",
                "ambiguous": len(tail_matches) == 0,
            }

    return merged


def compute_firing_stats(attributions: dict[str, list[dict]]) -> dict:
    result = {}
    for skill_name, records in attributions.items():
        result[skill_name] = {
            "fires": len(records),
            "sessions": len(set(r["session_id"] for r in records)),
        }
    return result

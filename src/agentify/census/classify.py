import re

FIRING_MODES = {
    "prompt": "prompt",
    "state": "state",
    "never": "never",
    "user-only": "user-only",
    "unknown": "unknown",
}


def classify_firing_mode(
    skill_name: str,
    fire_events: list[dict],
    sessions: list[dict],
) -> str:
    if not fire_events:
        return "never"
    min_gap = _compute_min_gap(fire_events, sessions)
    if min_gap is None or min_gap > 10:
        return "state"
    has_unnamed_fires = _has_unnamed_fires(fire_events, sessions, skill_name)
    if not has_unnamed_fires:
        return "user-only"
    if min_gap <= 3:
        return "prompt"
    return "state"


def _compute_min_gap(
    fire_events: list[dict], sessions: list[dict]
) -> int | None:
    min_gap = None
    session_map = {}
    for s in sessions:
        session_map[s["session_id"]] = s["messages"]
    for event in fire_events:
        sid = event.get("session_id", "")
        ts = event.get("timestamp", "")
        if sid not in session_map:
            continue
        messages = session_map[sid]
        for i, msg in enumerate(messages):
            if msg.get("timestamp") == ts or msg.get("session_id") == sid:
                gap = len(messages) - i
                if min_gap is None or gap < min_gap:
                    min_gap = gap
    return min_gap


def _has_unnamed_fires(
    fire_events: list[dict], sessions: list[dict], skill_name: str
) -> bool:
    session_map = {}
    for s in sessions:
        session_map[s["session_id"]] = s["messages"]
    for event in fire_events:
        sid = event.get("session_id", "")
        if sid not in session_map:
            continue
        messages = session_map[sid]
        for msg in messages:
            text = msg.get("content", "") or ""
            if re.search(rf"/{re.escape(skill_name)}\b", text):
                continue
            if skill_name.lower() in text.lower():
                continue
            return True
    return False


def classify_listing_status(
    skill_name: str,
    usage: dict,
    budget_info: dict,
    is_builtin: bool = False,
) -> str:
    if is_builtin:
        return "full"
    count = usage.get("usageCount", 0) or 0
    if count == 0:
        return "name-only"
    budget_mode = budget_info.get("mode", "fits")
    if budget_mode == "priority":
        return "truncated"
    return "full"

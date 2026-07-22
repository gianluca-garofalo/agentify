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


def _find_fire_index(messages: list[dict], event: dict) -> int | None:
    """Resolve the message position of a fire event.

    Prefer the event's own recorded index (identity-based, always exact).
    Fall back to a timestamp match only when it is unambiguous — a missing
    timestamp or one shared by more than one message can't safely locate
    the fire, and returning a wrong-but-plausible index is how a genuinely
    late fire gets silently miscounted as immediate. Ambiguous cases return
    None so callers fail safe (toward "state", never toward "prompt").
    """
    idx = event.get("index")
    if isinstance(idx, int) and 0 <= idx < len(messages):
        return idx
    ts = event.get("timestamp", "")
    if not ts:
        return None
    matches = [i for i, msg in enumerate(messages) if msg.get("timestamp") == ts]
    if len(matches) != 1:
        return None
    return matches[0]


def _preceding_user_index(messages: list[dict], fire_idx: int) -> int | None:
    for j in range(fire_idx, -1, -1):
        if messages[j].get("role") == "user":
            return j
    return None


def _compute_min_gap(
    fire_events: list[dict], sessions: list[dict]
) -> int | None:
    min_gap = None
    session_map = {}
    for s in sessions:
        session_map[s["session_id"]] = s["messages"]
    for event in fire_events:
        sid = event.get("session_id", "")
        if sid not in session_map:
            continue
        messages = session_map[sid]
        fire_idx = _find_fire_index(messages, event)
        if fire_idx is None:
            continue
        user_idx = _preceding_user_index(messages, fire_idx)
        if user_idx is None:
            continue
        gap = fire_idx - user_idx
        if min_gap is None or gap < min_gap:
            min_gap = gap
    return min_gap


_CONSENT_ONLY = (
    "yes", "yeah", "yep", "yup", "ok", "okay", "sure", "go ahead",
    "do it", "please do", "sounds good", "continue", "proceed",
)


def _mentions_skill(text: str, skill_name: str) -> bool:
    if not text:
        return False
    if re.search(rf"/{re.escape(skill_name)}\b", text):
        return True
    return skill_name.lower() in text.lower()


def _is_consent_only(text: str) -> bool:
    stripped = text.lower().rstrip(".!")
    return any(
        stripped == phrase or stripped.startswith(phrase + " ")
        for phrase in _CONSENT_ONLY
    )


def _classify_invocation(
    messages: list[dict], fire_idx: int | None, skill_name: str
) -> str:
    """Classify a single fire as "user" (named, or consented to by the
    user), "model" (the model reached for it unprompted), or
    "unclassifiable" (the fire's position in the transcript is unknown).

    A short consent-only reply ("yes", "go ahead") doesn't itself name the
    skill, so we walk back through consecutive consent turns to the user
    turn that actually proposed it — checking only the immediately
    preceding turn misses this and mislabels the fire "model".
    """
    if fire_idx is None:
        return "unclassifiable"
    user_idx = _preceding_user_index(messages, fire_idx)
    if user_idx is None:
        return "unclassifiable"
    while user_idx is not None:
        text = (messages[user_idx].get("content", "") or "").strip()
        if _mentions_skill(text, skill_name):
            return "user"
        if not _is_consent_only(text):
            break
        user_idx = _preceding_user_index(messages, user_idx - 1)
    return "model"


def _has_unnamed_fires(
    fire_events: list[dict], sessions: list[dict], skill_name: str
) -> bool:
    session_map = {}
    for s in sessions:
        session_map[s["session_id"]] = s["messages"]
    for event in fire_events:
        sid = event.get("session_id", "")
        if sid not in session_map:
            return True
        messages = session_map[sid]
        fire_idx = _find_fire_index(messages, event)
        if _classify_invocation(messages, fire_idx, skill_name) != "user":
            return True
    return False


def classify_invocations(
    skill_name: str, fire_events: list[dict], sessions: list[dict]
) -> dict:
    counts = {"user": 0, "model": 0, "unclassifiable": 0}
    session_map = {s["session_id"]: s["messages"] for s in sessions}
    for event in fire_events:
        sid = event.get("session_id", "")
        if sid not in session_map:
            counts["unclassifiable"] += 1
            continue
        messages = session_map[sid]
        fire_idx = _find_fire_index(messages, event)
        result = _classify_invocation(messages, fire_idx, skill_name)
        counts[result] += 1
    return counts


def classify_listing_status(
    skill_name: str,
    usage: dict,
    budget_info: dict,
    is_builtin: bool = False,
) -> str:
    if is_builtin:
        return "full"
    demoted = set(budget_info.get("demoted", []) or [])
    if skill_name not in demoted:
        return "full"
    return "name-only" if budget_info.get("mode") == "names-only" else "truncated"

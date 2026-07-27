import hashlib
import json
import os


def probe_cache_key(
    description: str,
    body: str,
    cohort_skills: list[str],
    skill_usage: dict,
    prompt: str,
    state_spec: str = "",
) -> str:
    usage_str = json.dumps(skill_usage, sort_keys=True)
    data = f"{description}|{body}|{sorted(cohort_skills)}|{usage_str}|{prompt}|{state_spec}"
    return hashlib.sha256(data.encode()).hexdigest()[:16]


def cached_result(cache_dir: str, key: str) -> dict | None:
    path = os.path.join(cache_dir, f"{key}.json")
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return None
    return None


def write_cache(cache_dir: str, key: str, result: dict) -> str:
    os.makedirs(cache_dir, exist_ok=True)
    tmp = os.path.join(cache_dir, f"{key}.tmp")
    path = os.path.join(cache_dir, f"{key}.json")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(result, f)
    os.replace(tmp, path)
    return path


def _first_sentence(text: str, max_len: int = 200) -> str:
    text = (text or "").strip()
    if not text:
        return ""
    for sep in (".", "\n"):
        idx = text.find(sep)
        if idx != -1:
            candidate = text[:idx].strip()
            if candidate:
                return candidate[:max_len]
    return text[:max_len]


_ASK_USER_FALLBACK = (
    "I'm not sure exactly how to phrase this -- can you help me get "
    "something done here?"
)


def build_probe_prompt(
    skill_name: str,
    skill_body: str = "",
    *,
    vocabulary: list[str] | None = None,
    organic_openers: list[str] | None = None,
) -> dict:
    """Build a probe prompt for `skill_name` without ever mirroring the
    skill's own name or description (Plan 3's mirror guard -- the
    description/name cannot also be the test set).

    Tries progressively weaker signal, in priority order:
      tier 1 -- mined vocabulary phrasings (the user's real words, via
                `memory.vocab.load_vocabulary`)
      tier 2 -- organic openers passed in by the caller
      tier 3 -- the skill BODY (SKILL.md instructions)
      tier 4 -- a generic ask-the-user fallback, when none of the above
                exist

    `skill_name` is accepted for logging/interface purposes only and is
    never interpolated into the returned prompt text.

    Returns `{"prompt": str, "tier": int}` so callers can report which
    tier actually produced the probe.
    """
    del skill_name
    if vocabulary:
        return {"prompt": vocabulary[0], "tier": 1}
    if organic_openers:
        return {"prompt": organic_openers[0], "tier": 2}
    body_prompt = _first_sentence(skill_body)
    if body_prompt:
        return {"prompt": body_prompt, "tier": 3}
    return {"prompt": _ASK_USER_FALLBACK, "tier": 4}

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
    data = f"{description}|{body}|{sorted(cohort_skills)}|{json.dumps(skill_usage, sort_keys=True)}|{prompt}|{state_spec}"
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


def build_probe_prompt(
    tier: int,
    skill_name: str,
    skill_body: str,
    vocabulary: list[str] | None = None,
    user_phrasings: list[str] | None = None,
) -> str:
    if tier == 3 and user_phrasings:
        return user_phrasings[0]
    if tier == 4 and skill_body:
        return f"Help me with {skill_name}"
    return f"I need {skill_name}"

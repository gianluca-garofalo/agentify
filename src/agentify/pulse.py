import json
import os

from agentify.census.inventory import (
    enumerate_plugin_skills,
    enumerate_project_skills,
    read_settings_precedence,
)


def _enumerate_user_skills(user_skills_dir: str) -> list[dict]:
    skills = []
    if not os.path.isdir(user_skills_dir):
        return skills
    for name in sorted(os.listdir(user_skills_dir)):
        skill_path = os.path.join(user_skills_dir, name, "SKILL.md")
        if os.path.isfile(skill_path):
            skills.append(
                {
                    "name": name,
                    "source": "user",
                    "path": skill_path,
                    "plugin": None,
                }
            )
    return skills


def run_pulse(
    project_dir: str,
    *,
    user_skills_dir: str | None = None,
    scope: str = "all",
) -> str:
    """Detect newly added skills since the last pulse snapshot.

    scope="all" (the default) mirrors everything the user can invoke in
    this project: project skills (`.claude/skills`), host user skills
    (`user_skills_dir`, defaulting to the real `~/.claude/skills`), and
    skills from enabled plugins (resolved via settings precedence, which
    also reads host-level settings files). scope="project" restricts the
    snapshot to project-local skills only, so a project-scoped pulse never
    mixes in host state -- use this for a strictly project-only view or for
    hermetic tests that must not depend on the host machine.
    """
    if scope not in ("all", "project"):
        raise ValueError(f"Unknown pulse scope: {scope!r}")
    snapshot_file = os.path.join(project_dir, ".agentify", "inventory_snapshot.json")
    current_skills = list(enumerate_project_skills(project_dir))
    if scope == "all":
        settings = read_settings_precedence(project_dir)
        user_dir = (
            user_skills_dir
            if user_skills_dir is not None
            else os.path.expanduser("~/.claude/skills")
        )
        current_skills += _enumerate_user_skills(user_dir)
        current_skills += enumerate_plugin_skills(settings)
    current_names = sorted(s["name"] for s in current_skills)
    if not os.path.exists(snapshot_file):
        os.makedirs(os.path.dirname(snapshot_file), exist_ok=True)
        with open(snapshot_file, "w", encoding="utf-8") as f:
            json.dump({"skills": current_names}, f)
        return ""
    try:
        with open(snapshot_file, encoding="utf-8") as f:
            snapshot = json.load(f)
    except (json.JSONDecodeError, OSError):
        return ""
    prev_names = snapshot.get("skills", [])
    added = [n for n in current_names if n not in prev_names]
    if added:
        msg = f"New skills detected: {', '.join(added)}. Run `agentify test` to check for collisions."
        os.makedirs(os.path.dirname(snapshot_file), exist_ok=True)
        with open(snapshot_file, "w", encoding="utf-8") as f:
            json.dump({"skills": current_names}, f)
        return msg
    return ""


_PULSE_COMMAND = "command -v agentify >/dev/null 2>&1 && agentify pulse"


def _settings_path(scope: str, project_dir: str) -> str:
    if scope == "user":
        override = os.environ.get("AGENTIFY_USER_SETTINGS_PATH")
        return override if override else os.path.expanduser("~/.claude/settings.json")
    if scope == "project":
        return os.path.join(project_dir, ".claude", "settings.json")
    if scope == "local":
        return os.path.join(project_dir, ".claude", "settings.local.json")
    raise ValueError(f"Unknown pulse hook scope: {scope!r}")


def _load_settings(path: str) -> dict:
    if not os.path.exists(path):
        return {}
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, OSError):
        return {}


def _dump_settings(data: dict) -> str:
    return json.dumps(data, indent=2, sort_keys=True) + "\n"


def _write_settings(path: str, data: dict) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(_dump_settings(data))


def _has_pulse_hook(data: dict) -> bool:
    for block in data.get("hooks", {}).get("SessionStart", []):
        for hook in block.get("hooks", []):
            if hook.get("type") == "command" and hook.get("command") == _PULSE_COMMAND:
                return True
    return False


def install_pulse_hook(*, scope: str, project_dir: str) -> str:
    path = _settings_path(scope, project_dir)
    data = _load_settings(path)
    if _has_pulse_hook(data):
        return f"Pulse hook already installed ({scope}: {path})"
    data.setdefault("hooks", {}).setdefault("SessionStart", []).append(
        {"hooks": [{"type": "command", "command": _PULSE_COMMAND}]}
    )
    _write_settings(path, data)
    return f"Installed pulse hook ({scope}: {path})"


def uninstall_pulse_hook(*, scope: str, project_dir: str) -> str:
    path = _settings_path(scope, project_dir)
    if not os.path.exists(path):
        return f"No pulse hook installed ({scope}: {path})"
    data = _load_settings(path)
    if not _has_pulse_hook(data):
        return f"No pulse hook installed ({scope}: {path})"

    session_start = data.get("hooks", {}).get("SessionStart", [])
    new_blocks = []
    for block in session_start:
        remaining_hooks = [
            hook
            for hook in block.get("hooks", [])
            if not (
                hook.get("type") == "command" and hook.get("command") == _PULSE_COMMAND
            )
        ]
        if remaining_hooks:
            new_block = dict(block)
            new_block["hooks"] = remaining_hooks
            new_blocks.append(new_block)

    if new_blocks:
        data["hooks"]["SessionStart"] = new_blocks
    else:
        data["hooks"].pop("SessionStart", None)
    if not data.get("hooks"):
        data.pop("hooks", None)

    if data:
        _write_settings(path, data)
    else:
        os.remove(path)
    return f"Removed pulse hook ({scope}: {path})"

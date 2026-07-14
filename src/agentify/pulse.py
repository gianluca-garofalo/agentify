import json
import os

from agentify.census.inventory import (
    enumerate_project_skills,
    enumerate_plugin_skills,
    enumerate_user_skills,
    read_settings_precedence,
)



def run_pulse(project_dir: str) -> str:
    snapshot_file = os.path.join(project_dir, ".agentify", "inventory_snapshot.json")
    settings = read_settings_precedence(project_dir)
    current_skills = (
        enumerate_project_skills(project_dir)
        + enumerate_user_skills()
        + enumerate_plugin_skills(settings)
    )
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

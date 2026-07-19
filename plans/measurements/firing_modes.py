#!/usr/bin/env python3
"""Per-skill firing-mode classification from census."""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from agentify.census.inventory import (
    enumerate_project_skills,
    enumerate_user_skills,
    enumerate_plugin_skills,
    read_settings_precedence,
)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", default=os.getcwd())
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    
    project_dir = args.project_dir
    corpus = args.corpus or os.path.expanduser("~/.claude/projects")
    
    settings = read_settings_precedence(project_dir)
    project_skills = enumerate_project_skills(project_dir)
    user_skills = enumerate_user_skills()
    plugin_skills = enumerate_plugin_skills(settings)
    
    all_skills = project_skills + user_skills + plugin_skills
    
    # For now, report unknown mode for all (would need full session replay to classify)
    # This is a placeholder; actual classification happens during census build
    modes = {s["name"]: "unknown" for s in all_skills}
    
    # Print JSON
    output = json.dumps(modes)
    print(output)
    
    if args.record:
        _record(modes, corpus)


def _record(modes, corpus):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    if not os.path.exists(path):
        data = {}
    else:
        with open(path) as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
    
    # Count by mode
    mode_counts = {}
    for mode in modes.values():
        mode_counts[mode] = mode_counts.get(mode, 0) + 1
    
    data["firing_modes"] = {
        "value": json.dumps(mode_counts),
        "script": "firing_modes.py",
        "measured_at": "2026-07-14",
        "corpus": corpus,
        "breakdown": modes,
    }
    
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()


#!/usr/bin/env python3
"""Print skills count by source from the census."""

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
    settings = read_settings_precedence(project_dir)
    
    project_skills = enumerate_project_skills(project_dir)
    user_skills = enumerate_user_skills()
    plugin_skills = enumerate_plugin_skills(settings)
    
    # Count by source
    counts = {
        "project": len(project_skills),
        "user": len(user_skills),
        "plugin": len(plugin_skills),
    }
    
    # Print as JSON for recordability
    output = json.dumps(counts)
    print(output)
    
    if args.record:
        _record(counts)


def _record(counts):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    if not os.path.exists(path):
        data = {}
    else:
        with open(path) as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
    
    # Record as a single number (total skills)
    total = sum(counts.values())
    data["skill_inventory"] = {
        "value": total,
        "script": "skill_inventory.py",
        "measured_at": "2026-07-14",
        "breakdown": counts,
    }
    
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()

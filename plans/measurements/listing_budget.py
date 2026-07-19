#!/usr/bin/env python3
"""Measure listing budget usage (chars used vs budget)."""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from agentify.census.inventory import (
    enumerate_project_skills,
    enumerate_user_skills,
    enumerate_plugin_skills,
    compute_listing_budget_rank,
    read_settings_precedence,
)
from agentify.census.usage import load_skill_usage, merge_skill_usage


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
    
    all_skills = project_skills + user_skills + plugin_skills
    
    # Get skill usage
    raw_usage = load_skill_usage()
    skill_names = [s["name"] for s in all_skills]
    merged_usage = merge_skill_usage(raw_usage, skill_names)
    
    # Compute budget
    budget = compute_listing_budget_rank(all_skills, merged_usage)
    
    chars_used = budget.get("chars_used", 0)
    budget_chars = budget.get("budget_chars", 1536)
    mode = budget.get("mode", "unknown")
    
    # Output as percentage for readability
    if budget_chars > 0:
        percentage = int((chars_used / budget_chars) * 100)
    else:
        percentage = 0
    
    output = f"{percentage}%"
    print(output)
    
    if args.record:
        _record(percentage, budget, args.corpus or os.path.expanduser("~/.claude/projects"))


def _record(percentage, budget, corpus):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    if not os.path.exists(path):
        data = {}
    else:
        with open(path) as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
    
    data["listing_budget"] = {
        "value": percentage,
        "script": "listing_budget.py",
        "measured_at": "2026-07-14",
        "corpus": corpus,
        "breakdown": budget,
    }
    
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()

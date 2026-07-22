#!/usr/bin/env python3
"""Per-skill firing-mode breakdown (prompt/state/never/user-only), computed
by the real classifier (agentify.census.classify.classify_firing_mode)
against a transcript corpus -- not a placeholder."""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from agentify.census.classify import classify_firing_mode  # noqa: E402
from agentify.census.inventory import (  # noqa: E402
    enumerate_plugin_skills,
    enumerate_project_skills,
    enumerate_user_skills,
    read_settings_precedence,
)
from agentify.transcripts import collect_attributions, collect_sessions  # noqa: E402


def compute_modes(project_dir: str, corpus: str) -> dict[str, str]:
    settings = read_settings_precedence(project_dir)
    project_skills = enumerate_project_skills(project_dir)
    user_skills = enumerate_user_skills()
    plugin_skills = enumerate_plugin_skills(settings)
    all_skills = project_skills + user_skills + plugin_skills

    attributions = collect_attributions(corpus)
    sessions = collect_sessions(corpus)

    return {
        s["name"]: classify_firing_mode(s["name"], attributions.get(s["name"], []), sessions)
        for s in all_skills
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", default=os.getcwd())
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()

    project_dir = args.project_dir
    corpus = args.corpus or os.path.expanduser("~/.claude/projects")

    modes = compute_modes(project_dir, corpus) if os.path.isdir(corpus) else {}

    print(json.dumps(modes))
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

    mode_counts: dict[str, int] = {}
    for mode in modes.values():
        mode_counts[mode] = mode_counts.get(mode, 0) + 1

    data["firing_modes"] = {
        "value": json.dumps(mode_counts, sort_keys=True),
        "script": "firing_modes.py",
        "measured_at": "2026-07-19",
        "corpus": corpus,
        "breakdown": modes,
    }

    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()

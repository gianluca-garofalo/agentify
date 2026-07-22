#!/usr/bin/env python3
"""Median gap (in turns) between a user prompt and the skill fire that
answers it, computed straight from attributionSkills in the transcripts
-- the same signal agentify.census.classify uses to distinguish
prompt-triggered from state-triggered skills."""

import argparse
import json
import os
import sys
from statistics import median

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from agentify.transcripts import iter_transcripts  # noqa: E402


def _session_gaps(corpus: str) -> list[int]:
    sessions: dict[str, list[dict]] = {}
    for entry in iter_transcripts(corpus):
        sessions.setdefault(entry["session_id"], []).append(entry)

    gaps = []
    for messages in sessions.values():
        last_user_idx = None
        for i, msg in enumerate(messages):
            if msg.get("role") == "user":
                last_user_idx = i
            elif msg.get("attributionSkills") and last_user_idx is not None:
                gaps.append(i - last_user_idx)
    return gaps


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", default=os.getcwd())
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()

    corpus = args.corpus or os.path.expanduser("~/.claude/projects")

    if not os.path.isdir(corpus):
        print(0)
        if args.record:
            _record(0, corpus)
        sys.exit(0)

    gaps = _session_gaps(corpus)
    value = int(median(gaps)) if gaps else 0
    print(value)
    if args.record:
        _record(value, corpus)


def _record(value, corpus):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    if not os.path.exists(path):
        data = {}
    else:
        with open(path) as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}

    data["fire_gap_median"] = {
        "value": value,
        "script": "fire_gap_median.py",
        "measured_at": "2026-07-19",
        "corpus": corpus,
    }

    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()

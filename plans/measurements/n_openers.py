#!/usr/bin/env python3
"""Print the count of opening user messages in the corpus."""

import argparse
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from agentify.suggest import collect_openers


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()
    corpus = args.corpus or os.path.expanduser("~/.claude/projects")
    if not os.path.isdir(corpus):
        print(0)
        if args.record:
            _record(0, corpus)
        sys.exit(0)
    openers = collect_openers(corpus)
    count = len(openers)
    print(count)
    if args.record:
        _record(count, corpus)


def _record(value, corpus):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    with open(path) as f:
        data = json.load(f)
    data["n_openers"] = {
        "value": value,
        "script": "n_openers.py",
        "measured_at": "2026-07-14",
        "corpus": corpus,
    }
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()

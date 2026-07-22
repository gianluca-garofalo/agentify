#!/usr/bin/env python3
"""Measure wall-clock time for a positive probe execution.

This measurement fundamentally requires launching the real `claude`
binary (Plan 3's sandboxed probe) -- it cannot be faked with a stub and
still mean anything. Rather than print a fake `0` when that binary is
unavailable (or, as here, is deliberately never invoked by this
pipeline), it is honest to skip and record why.
"""

import argparse
import json
import os
import shutil
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--project-dir", default=os.getcwd())
    parser.add_argument("--corpus", default=None)
    parser.add_argument("--record", action="store_true")
    args = parser.parse_args()

    corpus = args.corpus or os.path.expanduser("~/.claude/projects")

    if shutil.which("claude") is None:
        reason = "claude binary not on PATH -- wall-clock cannot be measured"
    else:
        reason = (
            "measuring live wall-clock would spend a real probe run against "
            "the real claude binary; this pipeline never invokes it automatically"
        )

    print(f"skipped: {reason}")
    if args.record:
        _record_skip(reason, corpus)
    sys.exit(0)


def _record_skip(reason, corpus):
    path = os.path.join(os.path.dirname(__file__), "results.json")
    data = {}
    if os.path.exists(path):
        with open(path) as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError:
                data = {}
    data["probe_wall_clock"] = {
        "skipped": True,
        "reason": reason,
        "script": "probe_wall_clock.py",
        "measured_at": "2026-07-19",
        "corpus": corpus,
    }
    with open(path, "w") as f:
        json.dump(data, f, indent=2)


if __name__ == "__main__":
    main()

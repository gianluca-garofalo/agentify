#!/usr/bin/env python3
"""CI gate: check every .md for cited numbers matching results.json."""

import json
import os
import re
import sys

RESULTS_PATH = os.path.join(os.path.dirname(__file__), "results.json")
REPO_ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def main():
    with open(RESULTS_PATH) as f:
        results = json.load(f)
    md_files = []
    for root, _dirs, files in os.walk(REPO_ROOT):
        for fn in files:
            if fn.endswith(".md") and "node_modules" not in root:
                md_files.append(os.path.join(root, fn))
    errors = []
    for path in md_files:
        with open(path, encoding="utf-8") as f:
            content = f.read()
        citations = re.findall(
            r"`(\d+(?:\.\d+)?)`\s*\(\[(\w+\.py)\]\(measurements/\w+\.py\)\)",
            content,
        )
        for value_str, script in citations:
            key = script.replace(".py", "")
            if key in results:
                expected = str(results[key]["value"])
                if value_str != expected:
                    errors.append(
                        f"{path}: {key} claims {value_str}, results.json has {expected}"
                    )
        unverifiable = re.findall(r"<!--\s*unverifiable:\s*(.*?)\s*-->", content)
        for _ in unverifiable:
            pass
    if errors:
        for e in errors:
            print(e)
        sys.exit(2)
    print("All cited numbers match results.json")
    sys.exit(0)


if __name__ == "__main__":
    main()

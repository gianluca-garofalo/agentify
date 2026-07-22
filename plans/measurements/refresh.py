#!/usr/bin/env python3
"""Run every measurement script and update results.json.

`check_docs.py` is excluded -- it *reads* results.json, it does not
produce a measurement. Every other script here is run for real, against
the fixture corpus, so results.json only ever holds genuinely measured
(or honestly skipped) values.
"""

import os
import subprocess
import sys

EXCLUDED = {"refresh.py", "check_docs.py"}


def _discover_scripts(here: str) -> list[str]:
    return sorted(
        fn for fn in os.listdir(here)
        if fn.endswith(".py") and fn not in EXCLUDED
    )


def main():
    here = os.path.dirname(__file__)
    corpus = os.path.join(here, "..", "..", "tests", "fixtures", "corpus")
    failed = []
    for script in _discover_scripts(here):
        path = os.path.join(here, script)
        r = subprocess.run(
            [sys.executable, path, "--corpus", corpus, "--record"],
            capture_output=True,
            text=True,
            timeout=30,
        )
        print(f"{script}: {r.stdout.strip()} ({r.returncode})")
        if r.returncode != 0:
            print(f"  stderr: {r.stderr.strip()}")
            failed.append(script)
    if failed:
        print(f"FAILED: {', '.join(failed)}")
        sys.exit(1)


if __name__ == "__main__":
    main()

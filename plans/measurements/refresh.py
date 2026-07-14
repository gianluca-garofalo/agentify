#!/usr/bin/env python3
"""Run every measurement script and update results.json."""

import os
import subprocess
import sys


SCRIPTS = [
    "n_openers.py",
]


def main():
    here = os.path.dirname(__file__)
    corpus = os.path.join(here, "..", "..", "tests", "fixtures", "corpus")
    for script in SCRIPTS:
        path = os.path.join(here, script)
        if os.path.exists(path):
            r = subprocess.run(
                [sys.executable, path, "--corpus", corpus, "--record"],
                capture_output=True,
                text=True,
                timeout=30,
            )
            print(f"{script}: {r.stdout.strip()} ({r.returncode})")
            if r.returncode != 0:
                print(f"  stderr: {r.stderr.strip()}")


if __name__ == "__main__":
    main()

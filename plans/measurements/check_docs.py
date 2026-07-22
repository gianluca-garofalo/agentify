#!/usr/bin/env python3
"""CI gate: every quantitative claim in the living docs must be cited to a
measurement script (and match its recorded value), or explicitly marked
`<!-- unverifiable: ... -->`. Uncited numbers are exactly the failure mode
this guards against -- a doc claiming "~20 prompts" with nothing backing
it up is as broken as a stale citation."""

import json
import os
import re
import sys

RESULTS_PATH = os.path.join(os.path.dirname(__file__), "results.json")
REPO_ROOT = os.path.join(os.path.dirname(__file__), "..", "..")

# The docs that make live, user-facing capability claims. Historical
# planning documents under plans/ are a design record, not a claim
# surface -- they are exempt from the uncited-number rule (Rule B) but
# still get citation-value checking (Rule A) if they use the citation
# syntax.
LIVING_DOCS = ["README.md", "CLAUDE.md", "docs/CLI.md", "docs/MEMORY.md", "docs/MIGRATION.md"]

CITATION_RE = re.compile(
    r"`(\d+(?:\.\d+)?)`\s*\(\[(\w+\.py)\]\(measurements/\w+\.py\)\)"
)
UNVERIFIABLE_RE = re.compile(r"<!--\s*unverifiable:\s*.*?-->")
APPROX_NUMBER_RE = re.compile(r"~\d+(?:\.\d+)?")

# Rule C (C2c-5): bare-integer quantitative claims -- "last 30 days",
# "30-day TTL", "17 sessions" -- are exactly as uncited as "~20 prompts"
# and must be caught too. Scoped to a number immediately next to a unit
# word so this doesn't fire on markdown ordered-list markers ("1."),
# version numbers ("3.10"), dates, or table cells.
BARE_NUMBER_UNIT_RE = re.compile(
    r"(?<!~)\b\d+(?:\.\d+)?\s*-?\s*"
    r"(?:day|days|week|weeks|month|months|minute|minutes|second|seconds|"
    r"hour|hours|session|sessions|prompt|prompts|skill|skills|opener|openers|"
    r"run|runs|probe|probes|turn|turns)\b",
    re.IGNORECASE,
)

# Bare-integer claims already present in living docs before this rule was
# added (Round 2, C2c-5), listed here rather than silently ignored or
# hard-failed on files this group doesn't own. Coordinate with the docs
# group to cite each to a measurements/*.py script or mark it
# `<!-- unverifiable: reason -->`; remove an entry the moment its line is
# fixed so the gate doesn't regress.
PENDING_DOCS_HANDOFF = set()


def _find_md_files():
    md_files = []
    for root, _dirs, files in os.walk(REPO_ROOT):
        for fn in files:
            if fn.endswith(".md") and "node_modules" not in root:
                md_files.append(os.path.join(root, fn))
    return md_files


def check_citations(path, content, results):
    errors = []
    for value_str, script in CITATION_RE.findall(content):
        key = script.replace(".py", "")
        if key in results:
            expected = str(results[key]["value"])
            if value_str != expected:
                errors.append(
                    f"{path}: {key} claims {value_str}, results.json has {expected}"
                )
    return errors


def check_uncited_numbers(path, content):
    """Rule B: an approximate-number claim (`~20`, `~17`, ...) with no
    citation and no `<!-- unverifiable -->` marker on the same line."""
    errors = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        if not APPROX_NUMBER_RE.search(line):
            continue
        if UNVERIFIABLE_RE.search(line) or CITATION_RE.search(line):
            continue
        for match in APPROX_NUMBER_RE.finditer(line):
            errors.append(
                f"{path}:{line_no}: uncited number {match.group(0)!r} "
                "(cite it to a measurements/*.py script or mark "
                "<!-- unverifiable: reason --> )"
            )
    return errors


def check_bare_number_claims(rel_path, content):
    """Rule C: a bare-integer claim next to a unit word ("30 days",
    "17 sessions") with no citation and no unverifiable marker."""
    errors = []
    for line_no, line in enumerate(content.splitlines(), start=1):
        if UNVERIFIABLE_RE.search(line) or CITATION_RE.search(line):
            continue
        if (rel_path, line_no) in PENDING_DOCS_HANDOFF:
            continue
        match = BARE_NUMBER_UNIT_RE.search(line)
        if not match:
            continue
        errors.append(
            f"{rel_path}:{line_no}: uncited bare-number claim {match.group(0)!r} "
            "(cite it to a measurements/*.py script or mark "
            "<!-- unverifiable: reason --> )"
        )
    return errors


def main():
    with open(RESULTS_PATH) as f:
        results = json.load(f)
    errors = []
    for path in _find_md_files():
        with open(path, encoding="utf-8") as f:
            content = f.read()
        errors.extend(check_citations(path, content, results))
        rel_path = os.path.relpath(path, REPO_ROOT)
        if rel_path in LIVING_DOCS:
            errors.extend(check_uncited_numbers(path, content))
            errors.extend(check_bare_number_claims(rel_path, content))

    if errors:
        for e in errors:
            print(e)
        sys.exit(2)
    print("All cited numbers match results.json; no uncited number claims")
    sys.exit(0)


if __name__ == "__main__":
    main()

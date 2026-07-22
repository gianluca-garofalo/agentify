> **STATUS: PARTIAL 2026-07-19 — reconciled. Task 5 (packaging metadata) is done. Task 1 (the
> git-history rewrite) is now N/A: `.git` has been intentionally removed from this project, so
> there is no history left to preserve, rewrite, or force-push — the whole task is moot, not
> outstanding. A `build` + `twine check` CI job was added (Task 4, partial — no Trusted-Publishing
> release workflow exists yet). The PyPI name `agentify` is still taken, so release is still
> blocked — and the user has deprioritized PyPI for now, so this is not being chased further at
> present.**

# Plan 9 — Ship: git history, releases, and repo hygiene

**Runs alongside everything — the commit discipline below applies from Plan 1's first commit.**
The history-rewrite step happens once, before Plan 1 lands; the release steps happen after Plans
7 and 8. Estimated: half a day of actual work, spread across the project.

## Why this is a plan

A professional repo is not just working code: it is a history a stranger can read, releases a
stranger can install, and metadata a stranger can trust. Two of those are currently broken in
ways no other plan covers:

- **The PyPI name `agentify` is taken.** Verified 2026-07-14 against
  `pypi.org/pypi/agentify/json`: an existing package, author literally *"Your Name"*, MIT, a
  placeholder — but it holds the name. **Every `pip install agentify` in the README and Plan 7 is
  currently a false promise.** <!-- unverifiable: PyPI state can change; re-check before release -->
- **The version story already contradicts itself.** `CHANGELOG.md` contains a `0.3.0` entry
  (dated 2026-07-11) celebrating the pattern miner and "6 new tests (53 total)" — describing
  exactly the code Plan 1 deletes — while `pyproject.toml` says `0.2.0`. Nothing was ever
  released to PyPI. A changelog that flatters deleted code is the same disease as the CLAUDE.md
  that announced nine skills.

---

## Task 1 — The history decision (do this before Plan 1's first commit)

The current history is 11 commits whose messages assert things that were never true ("68 tests
covering…", "robust checkpoint deserialization" on a server that never connected). The user has
approved a rewrite. **But do not delete the past — archive it.** This project's whole ethos is
honesty about failure; the CHANGELOG (Plan 7 Task 5) explicitly tells users what was broken, and
that claim should stay checkable.

```bash
git tag v0.2-archive                       # the honest tombstone
git branch archive/v0.2                    # keep it reachable by name
git push origin v0.2-archive archive/v0.2

git checkout --orphan fresh                # new root
git rm -rf --cached . && git clean -fdx -e plans -e .git   # (adapt; keep what the new era starts from)
# first commits, in order:
#   docs(plans): the execution plans and architecture contract
#   …then Plan 1 onward, as below
git branch -M fresh main
git push --force origin main
```

Rules:

- **The first commit of the new history is `plans/`** — the spec precedes the code, and a reader
  of commit #1 understands everything that follows.
- Force-pushing `main` is acceptable **only because** this is a solo repo with no forks, no open
  PRs, and no dependents. State that in the commit that documents the rewrite. If any of those
  stops being true between now and execution, the rewrite is off — archive branch only.
- `README.md` on `main` links to `archive/v0.2` in one line ("the 0.2 MCP server this replaced,
  preserved warts and all"), and `docs/MIGRATION.md` (Plan 7) points there too.

## Task 2 — Commit discipline during execution (Plans 1–8)

- **Conventional prefixes** (`feat:` `fix:` `refactor:` `docs:` `test:` `chore:`), matching the
  repo's own devkit standard. **No `Co-Authored-By` trailers** — also the repo standard.
- **One logical change per commit.** Plan 1 is not one commit; it is roughly one per task
  (delete MCP server; delete dead tools; fix skill writer; fix verifier false-green; …). A
  reviewer must be able to `git show` any commit and see one decision.
- **Every commit is green**: `pytest` and `ruff check .` pass at every commit on `main`, from the
  very first code commit (Plan 1 Task 0 makes the suite run *first* for exactly this reason).
- **One branch + PR per plan** (`plan/1-demolition`, `plan/2-census`, …). Self-merged is fine —
  the PR exists so CI runs on the whole plan, and so the PR description can quote the plan's
  acceptance criteria with checkboxes ticked. The PR is the plan's "Report back".
- Commit messages state **what is true after the commit**, not what the author hoped ("verify:
  unconfigured verifier now fails closed", not "improve verifier robustness"). The archived
  history is the cautionary example.

## Task 3 — The name (a user decision; blocks the release, not the work)

Options, honestly weighed:

| Option | Cost | Note |
|---|---|---|
| **PEP 541 transfer request** for `agentify` | An issue on pypa/pypi-support; typically weeks–months, no guarantee | The squatting package is a near-empty placeholder — a decent case. **File it early; do not block on it.** |
| **New distribution name** (e.g. `agentify-cc`, `claude-agentify`) | Rename in pyproject; import stays `agentify` | Dist name ≠ import name is common and fine (`beautifulsoup4`/`bs4`). |
| **Rename the project outright** | Repo + package + docs | Only worth it if a strictly better name exists. |

Until the name is settled, **no doc may say `pip install agentify`.** Quick-starts say
`pip install git+https://github.com/gianluca-garofalo/agentify.git` (works today, honest). Plan 7
inherits this rule.

## Task 4 — Versioning and releases

- The rebuild ships as **`0.3.0`** (pyproject already goes to `0.3.0.dev0` in Plan 1 Task 9).
- **Rewrite `CHANGELOG.md`**: the phantom `0.3.0` pattern-miner entry is folded into an
  `0.2.x (archived, unreleased)` section with one honest line — it described code that never
  worked and was never released. The new `0.3.0` entry is Plan 7 Task 5's "what was broken" text.
  Keep the [Keep a Changelog](https://keepachangelog.com) shape the file already has.
- Release = annotated tag `v0.3.0` + GitHub Release whose body is the CHANGELOG entry, cut only
  when Plans 7 and 8's acceptance criteria are green.
- PyPI publishing (once the name exists): **Trusted Publishing** (GitHub OIDC) from a
  `release.yml` workflow triggered on the tag — no API token in secrets. Add `python -m build` +
  `twine check dist/*` to CI *now* so packaging breakage is caught before the first release, not
  during it.

## Task 5 — Packaging and repo metadata

- `pyproject.toml` gains: `readme`, `license`, `keywords`, `classifiers` (Development Status,
  Python versions 3.10–3.13, Environment :: Console), and `[project.urls]`
  (Homepage/Repository/Changelog/Issues). Currently it has none of these.
- `gh repo edit`: one-line description matching pyproject's, topics
  (`claude-code`, `skills`, `cli`, `developer-tools`, `llm`).
- `.gitignore` additions: `.claude/settings.local.json` (project settings are committable —
  that's the `skillOverrides` story — local ones are not), `dist/`, `build/`.
- **Do not cargo-cult**: no CODE_OF_CONDUCT, no issue-template forest, no SECURITY.md theatre for
  a solo 0.3 tool. Add them when there is a second contributor. `CONTRIBUTING.md` (rewritten by
  Plan 7) is enough.

---

## Acceptance criteria

- [ ] Old history preserved at `archive/v0.2` + `v0.2-archive` tag; new `main` starts with the
      plans commit; README links the archive. — **N/A.** `.git` has been intentionally removed
      from this project; there is no history to have preserved, and nothing to check here.
- [ ] Every commit on new `main` is conventional, green, and single-purpose; each plan landed via
      a PR quoting its acceptance criteria. — **N/A**, same reason: no `.git`, no commits, no PRs
      to inspect.
- [ ] No document promises `pip install agentify` while the PyPI name is unresolved; the git
      install line is what quick-starts show. PEP 541 request filed (or explicitly declined, with
      the chosen dist name recorded in `memory/decisions/`). — The install-line half holds
      (README shows the `git+https://` form, not `pip install agentify`). The PEP 541 half does
      not: no filed request or recorded decline exists in this repo, and PyPI has been
      deprioritized by the user rather than actively pursued.
- [x] CHANGELOG rewritten: phantom 0.3.0 folded into an archived 0.2.x section; new 0.3.0 states
      what was broken.
- [ ] `python -m build` + `twine check` pass in CI; release workflow uses Trusted Publishing. —
      The build+twine check half is done (`build-check` job in `.github/workflows/ci.yml`). There
      is no `release.yml` and no Trusted-Publishing workflow — moot while release is blocked on
      the PyPI name.
- [ ] pyproject metadata complete; repo description + topics set; `.gitignore` covers
      `settings.local.json` and build artifacts. — pyproject metadata (readme, license, keywords,
      classifiers, `project.urls`) and the `.gitignore` entries are both done. "Repo description +
      topics set" is not verifiable here: `.git` is gone, so there is no GitHub remote for `gh repo
      edit` to have acted on.

## The proof

`git log --oneline` on the new `main`, top to bottom, reads as the story of the plans being
executed — and a stranger running the quick-start from the README gets a working install with no
step failing. If either is false, this plan is not done.

import argparse
import json
import os
import subprocess
import sys

import pytest

from agentify import main


FAKE_CLAUDE = os.path.join(os.path.dirname(__file__), "fake_claude.py")
SRC_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "src")


@pytest.fixture(autouse=True)
def _no_real_claude_help(monkeypatch):
    # enumerate_native_flags() shells out to `claude --help`; never let a
    # test touch the real binary, even for a read-only flag probe.
    monkeypatch.setattr(main, "enumerate_native_flags", lambda: {"flags": [], "slash_commands": []})


def _status_args(project_dir, corpus, json_out=True, team=False):
    return argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        json=json_out,
        team=team,
        verbose=False,
    )


def _write_transcript(corpus_dir, session_id, cwd, skill_name):
    corpus_dir.mkdir(parents=True, exist_ok=True)
    path = corpus_dir / f"{session_id}.jsonl"
    path.write_text(
        json.dumps(
            {
                "role": "assistant",
                "cwd": str(cwd),
                "timestamp": "2026-01-01T00:00:00Z",
                "attributionSkills": [{"skill": skill_name}],
            }
        )
        + "\n"
    )


def test_dev_session_exclude_cwd_is_never_the_analyzed_project(tmp_path):
    # A6: exclusion must never target the project actually under census.
    assert main.dev_session_exclude_cwd(str(tmp_path)) != os.path.abspath(str(tmp_path))


def test_cmd_status_keeps_own_project_fire_counts(tmp_path, capsys):
    project_dir = tmp_path / "proj"
    skill_dir = project_dir / ".claude" / "skills" / "commit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: commit skill\n---\nbody\n")

    corpus = tmp_path / "corpus"
    _write_transcript(corpus, "s1", project_dir, "commit")

    main.cmd_status(_status_args(project_dir, corpus))
    out = capsys.readouterr().out
    data = json.loads(out)
    commit_entry = next(s for s in data["skills"] if s["name"] == "commit")
    assert commit_entry["fires"] == 1


def test_cmd_status_team_flag(tmp_path, capsys):
    project_dir = tmp_path / "proj"
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    main.cmd_status(_status_args(project_dir, corpus, json_out=False, team=True))
    out = capsys.readouterr().out
    assert "TEAM POLICY" in out


def test_cmd_list_runs(tmp_path, capsys):
    project_dir = tmp_path / "proj"
    skill_dir = project_dir / ".claude" / "skills" / "commit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: commit skill\n---\nbody\n")
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    args = argparse.Namespace(project_dir=str(project_dir), corpus=str(corpus), verbose=False)
    main.cmd_list(args)
    out = capsys.readouterr().out
    assert "SKILLS" in out
    assert "commit" in out


def test_cmd_test_dry_run(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    project_dir = tmp_path / "proj"
    skill_dir = project_dir / ".claude" / "skills" / "commit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: commit skill\n---\nbody\n")
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new=None,
        all=False,
        dry_run=True,
        max_runs=None,
        budget_minutes=None,
        json=True,
    )
    main.cmd_test(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["dry_run"] is True
    assert "commit" in data["would_probe"]


def test_cmd_test_live_fire_with_fake_claude(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    project_dir = tmp_path / "proj"
    skill_dir = project_dir / ".claude" / "skills" / "commit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: commit skill\n---\nbody\n")
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new=None,
        all=False,
        dry_run=False,
        max_runs=None,
        budget_minutes=None,
        json=True,
    )
    main.cmd_test(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["cohort_fires"]["commit"] == 1
    assert data["collision_matrix"]["commit"] == ["commit"]


def test_cmd_enable_disable_roundtrip(tmp_path, capsys):
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    args = argparse.Namespace(project_dir=str(project_dir), user=False, project=True, verbose=False)
    main.cmd_enable(args)
    settings_path = project_dir / ".claude" / "settings.json"
    assert settings_path.exists()
    assert "Installed" in capsys.readouterr().out

    main.cmd_disable(args)
    assert "Removed" in capsys.readouterr().out
    assert not settings_path.exists()


def test_cmd_suggest_offline_when_claude_missing(tmp_path, capsys, monkeypatch):
    # Never invoke the real claude binary from tests -- force a bogus path
    # so the offline path is exercised deterministically regardless of
    # whether a real `claude` happens to be on PATH in this environment.
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", "/nonexistent/claude-bin-xyz")
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = os.path.join(os.path.dirname(__file__), "fixtures", "corpus")
    args = argparse.Namespace(
        project_dir=str(project_dir), corpus=corpus, json=False, verbose=False,
    )
    with pytest.raises(SystemExit) as exc_info:
        main.cmd_suggest(args)
    assert exc_info.value.code == 1
    out = capsys.readouterr().out
    assert "Analysis unavailable" in out


def test_cmd_test_new_reads_skill_md_from_path(tmp_path, capsys, monkeypatch):
    # C2c-1: --new PATH must read the real SKILL.md (frontmatter description
    # + body) rather than fabricating an empty-description stub. Proof: the
    # probe tier is 3 (body-derived) -- an empty stub would fall through to
    # tier 4 (the generic ask-the-user fallback) since there's no vocabulary
    # or organic openers in this fresh project.
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "backup-helper")
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    new_skill_dir = tmp_path / "external-skill" / "backup-helper"
    new_skill_dir.mkdir(parents=True)
    (new_skill_dir / "SKILL.md").write_text(
        "---\n"
        "name: backup-helper\n"
        "description: Handles routine data snapshot backups\n"
        "---\n"
        "Please back up my data before running any risky migration.\n"
    )

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new=str(new_skill_dir),
        all=False,
        dry_run=False,
        max_runs=None,
        budget_minutes=None,
        json=True,
    )
    main.cmd_test(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["cohort_fires"]["backup-helper"] == 1
    assert data["probe_tiers"]["backup-helper"] == 3


def test_cmd_test_new_bare_name_falls_back_to_stub(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new="not-a-real-path-skill",
        all=False,
        dry_run=True,
        max_runs=None,
        budget_minutes=None,
        json=True,
    )
    main.cmd_test(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert "not-a-real-path-skill" in data["would_probe"]


def test_load_new_skill_target_accepts_skill_md_file_directly(tmp_path):
    skill_md = tmp_path / "my-skill" / "SKILL.md"
    skill_md.parent.mkdir(parents=True)
    skill_md.write_text("---\ndescription: does a thing\n---\nBody text here.\n")
    target = main.load_new_skill_target(str(skill_md))
    assert target["name"] == "my-skill"
    assert target["description"] == "does a thing"
    assert "Body text here." in target["body"]


def test_load_new_skill_target_returns_none_for_missing_path():
    assert main.load_new_skill_target("/no/such/path/at/all") is None


def test_cmd_fix_delivers_when_skill_fires(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "migrate")
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for i, text in enumerate(
        ["help me migrate the db", "migration is failing", "need a migration", "db schema change"]
    ):
        (corpus / f"s{i}.jsonl").write_text(
            json.dumps({"type": "user", "role": "user", "content": text, "cwd": "", "timestamp": ""}) + "\n"
        )

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skill="migrate",
        max_retries=3,
        json=True,
    )
    main.cmd_fix(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["pass"] is True
    assert data["delivered"] is True
    assert data["fallback"] is None
    assert (project_dir / ".claude" / "skills" / "migrate" / "SKILL.md").exists()


def test_cmd_fix_fallback_when_skill_never_fires(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    for i, text in enumerate(
        ["help me migrate the db", "migration is failing", "need a migration", "db schema change"]
    ):
        (corpus / f"s{i}.jsonl").write_text(
            json.dumps({"type": "user", "role": "user", "content": text, "cwd": "", "timestamp": ""}) + "\n"
        )

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skill="migrate",
        max_retries=1,
        json=True,
    )
    main.cmd_fix(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["delivered"] is False
    assert data["fallback"] is not None
    assert data["fallback"]["command"] == "/migrate"
    assert not (project_dir / ".claude" / "skills" / "migrate" / "SKILL.md").exists()

    # Human-readable mode surfaces the same fallback recommendation.
    args_human = argparse.Namespace(**{**vars(args), "json": False})
    main.cmd_fix(args_human)
    human_out = capsys.readouterr().out
    assert "FALLBACK" in human_out
    assert "/migrate" in human_out


def test_cmd_fix_writes_suppression_entry_when_recommended(tmp_path, monkeypatch, capsys):
    import agentify.loop as loop_module

    def fake_run_closed_loop(*args, **kwargs):
        return {
            "pass": False,
            "delivered": False,
            "refused": False,
            "clean_fires": 0,
            "n": 2,
            "attempts": 1,
            "diagnosis": {"diagnosis": "demoted by listing budget", "fix": "free space with skillOverrides"},
            "fallback": None,
            "fallback_rate": 0.0,
            "generate_vs_hint": 1.0,
            "skill_overrides_suggestion": ["old-unused-skill"],
            "demoted": True,
            "raw_fires": 0,
            "collisions": [],
            "budget_info": {},
            "artifact": {"name": "migrate", "description": "d", "instructions": "i"},
        }

    monkeypatch.setattr(loop_module, "run_closed_loop", fake_run_closed_loop)
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skill="migrate",
        max_retries=3,
        json=True,
    )
    main.cmd_fix(args)
    capsys.readouterr()

    from agentify.memory.store import list_entries

    entries = list_entries(str(project_dir), entry_type="suppression")
    assert len(entries) == 1
    assert entries[0]["extra"]["skill"] == "migrate"
    assert "old-unused-skill" in entries[0]["body"]


def test_cmd_enable_default_scope_is_local(tmp_path, capsys):
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    args = argparse.Namespace(
        project_dir=str(project_dir), user=False, project=False, local=False, verbose=False
    )
    main.cmd_enable(args)
    out = capsys.readouterr().out
    assert (project_dir / ".claude" / "settings.local.json").exists()
    assert not (project_dir / ".claude" / "settings.json").exists()
    assert "local" in out

    main.cmd_disable(args)
    assert not (project_dir / ".claude" / "settings.local.json").exists()


def test_cmd_suggest_json_offline_exits_1(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", "/nonexistent/claude-bin-xyz")
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = os.path.join(os.path.dirname(__file__), "fixtures", "corpus")
    args = argparse.Namespace(
        project_dir=str(project_dir), corpus=corpus, json=True, verbose=False,
    )
    with pytest.raises(SystemExit) as exc_info:
        main.cmd_suggest(args)
    assert exc_info.value.code == 1
    out = capsys.readouterr().out
    data = json.loads(out)
    assert data["offline"] is True


def test_populate_inventory_memory_writes_entries(tmp_path):
    project_dir = str(tmp_path)
    inputs = {
        "native": {"flags": ["--verbose"], "slash_commands": ["/insights"]},
        "all_skills": [{"name": "builtin-thing", "source": "builtin", "description": "d"}],
        "plugin_skills": [{"name": "plugin-skill-a", "plugin": "demo@marketplace"}],
        "plugin_commands": [{"name": "plugin-cmd-a", "plugin": "demo@marketplace"}],
        "plugin_agents": [{"name": "plugin-agent-a", "plugin": "demo@marketplace"}],
    }
    main._populate_inventory_memory(project_dir, inputs)
    from agentify.memory.store import list_entries

    entries = list_entries(project_dir, entry_type="inventory")
    ids = {e["id"] for e in entries}
    assert "inventory/native-cli" in ids
    assert "inventory/builtin-builtin-thing" in ids
    assert "inventory/plugin-skill-plugin-skill-a" in ids
    assert "inventory/plugin-command-plugin-cmd-a" in ids
    assert "inventory/plugin-agent-plugin-agent-a" in ids


def test_cmd_test_scope_project_excludes_user_skills(tmp_path, capsys, monkeypatch):
    # Round 3: host ~/.claude/skills must not bleed into a project-scoped
    # probe pool. Fake a host user skill via enumerate_user_skills and
    # confirm --scope project keeps it out of run_trigger_test's inputs.
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    project_dir = tmp_path / "proj"
    skill_dir = project_dir / ".claude" / "skills" / "commit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: commit skill\n---\nbody\n")
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    monkeypatch.setattr(
        main,
        "enumerate_user_skills",
        lambda: [
            {
                "name": "find-skills",
                "source": "user",
                "path": None,
                "plugin": None,
                "description": "",
            }
        ],
    )

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new=None,
        all=False,
        dry_run=True,
        max_runs=None,
        budget_minutes=None,
        json=True,
        scope="project",
    )
    main.cmd_test(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    probed = data["would_probe"] + data["passive_answered"] + data["state_skipped"]
    assert "commit" in probed
    assert "find-skills" not in probed


def test_cmd_test_scope_all_still_includes_user_skills(tmp_path, capsys, monkeypatch):
    # Default/--scope all must stay unchanged (no regression).
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    project_dir = tmp_path / "proj"
    skill_dir = project_dir / ".claude" / "skills" / "commit"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text("---\ndescription: commit skill\n---\nbody\n")
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    monkeypatch.setattr(
        main,
        "enumerate_user_skills",
        lambda: [
            {
                "name": "find-skills",
                "source": "user",
                "path": None,
                "plugin": None,
                "description": "",
            }
        ],
    )

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new=None,
        all=False,
        dry_run=True,
        max_runs=None,
        budget_minutes=None,
        json=True,
        scope="all",
    )
    main.cmd_test(args)
    out = capsys.readouterr().out
    data = json.loads(out)
    probed = data["would_probe"] + data["passive_answered"] + data["state_skipped"]
    assert "commit" in probed
    assert "find-skills" in probed


def test_cmd_pulse_scope_project(tmp_path, capsys, monkeypatch):
    import agentify.pulse as pulse_module

    captured = {}

    def fake_run_pulse(project_dir, **kwargs):
        captured["project_dir"] = project_dir
        captured["kwargs"] = kwargs
        return ""

    monkeypatch.setattr(pulse_module, "run_pulse", fake_run_pulse)
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    args = argparse.Namespace(project_dir=str(project_dir), verbose=False, scope="project")
    main.cmd_pulse(args)
    assert captured["kwargs"].get("scope") == "project"


def test_cmd_pulse_default_scope_is_all(tmp_path, monkeypatch):
    import agentify.pulse as pulse_module

    captured = {}

    def fake_run_pulse(project_dir, **kwargs):
        captured["kwargs"] = kwargs
        return ""

    monkeypatch.setattr(pulse_module, "run_pulse", fake_run_pulse)
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    args = argparse.Namespace(project_dir=str(project_dir), verbose=False, scope="all")
    main.cmd_pulse(args)
    assert captured["kwargs"].get("scope") == "all"


def test_cmd_test_populates_vocabulary_memory(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", FAKE_CLAUDE)
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()
    (corpus / "s1.jsonl").write_text(
        json.dumps(
            {"type": "user", "role": "user", "content": "help me tidy up the repo", "cwd": "", "timestamp": ""}
        )
        + "\n"
    )

    args = argparse.Namespace(
        project_dir=str(project_dir),
        corpus=str(corpus),
        verbose=False,
        skills=[],
        new=None,
        all=False,
        dry_run=True,
        max_runs=None,
        budget_minutes=None,
        json=True,
    )
    main.cmd_test(args)
    capsys.readouterr()
    from agentify.memory.vocab import load_vocabulary

    assert "help me tidy up the repo" in load_vocabulary(str(project_dir))


def test_python_dash_m_agentify_status_json(tmp_path):
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    # This spawns a real subprocess (out of monkeypatch's reach) that runs
    # census, which shells out to `claude --help`. Put a harmless no-op
    # "claude" ahead on PATH so the real binary is never touched.
    fake_bin_dir = tmp_path / "fakebin"
    fake_bin_dir.mkdir()
    fake_claude_path = fake_bin_dir / "claude"
    fake_claude_path.write_text("#!/bin/sh\nexit 0\n")
    fake_claude_path.chmod(0o755)

    env = dict(os.environ)
    env["PYTHONPATH"] = SRC_DIR
    env["PATH"] = f"{fake_bin_dir}{os.pathsep}{env.get('PATH', '')}"
    result = subprocess.run(
        [
            sys.executable, "-m", "agentify",
            "--project-dir", str(project_dir),
            "--corpus", str(corpus),
            "status", "--json",
        ],
        capture_output=True,
        text=True,
        env=env,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    data = json.loads(result.stdout)
    assert "skills" in data


def test_cli_global_arguments_positioning(tmp_path, capsys, monkeypatch):
    # Test that global arguments like --corpus and --project-dir work both before and after subcommands
    project_dir = tmp_path / "proj"
    project_dir.mkdir()
    corpus = tmp_path / "corpus"
    corpus.mkdir()

    # Stub main._build_census to check what was parsed
    original_build_census = main._build_census
    captured_args = []

    def stub_build_census(proj_dir, corp_root):
        captured_args.append((proj_dir, corp_root))
        return original_build_census(proj_dir, corp_root)

    monkeypatch.setattr(main, "_build_census", stub_build_census)

    # 1. Before subcommand: python -m agentify --project-dir <proj> --corpus <corp> status
    monkeypatch.setattr(
        sys,
        "argv",
        ["agentify", "--project-dir", str(project_dir), "--corpus", str(corpus), "status", "--json"],
    )
    main.main()
    assert len(captured_args) == 1
    assert captured_args[0] == (str(project_dir), str(corpus))

    captured_args.clear()

    # 2. After subcommand: python -m agentify status --json --project-dir <proj> --corpus <corp>
    monkeypatch.setattr(
        sys,
        "argv",
        ["agentify", "status", "--json", "--project-dir", str(project_dir), "--corpus", str(corpus)],
    )
    main.main()
    assert len(captured_args) == 1
    assert captured_args[0] == (str(project_dir), str(corpus))

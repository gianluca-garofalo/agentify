import os

from agentify.loop import (
    split_evidence,
    generate_artifact,
    rewrite_artifact,
    _test_generated_skill,
    run_closed_loop,
)

FAKE_CLAUDE = os.path.join(os.path.dirname(__file__), "fake_claude.py")


def test_split_evidence():
    msgs = ["a", "b", "c", "d"]
    fit, test = split_evidence(msgs, held_out_ratio=0.5)
    assert len(fit) > 0
    assert len(test) > 0
    assert len(fit) + len(test) == len(msgs)


def test_split_evidence_small():
    msgs = ["only"]
    fit, test = split_evidence(msgs)
    assert len(fit) == 1
    assert len(test) == 0


def test_split_no_overlap():
    msgs = ["a", "b", "c", "d"]
    fit, test = split_evidence(msgs, held_out_ratio=0.5)
    for m in fit:
        assert m not in test


def test_generate_artifact_uses_claude_bin(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_DESCRIPTION", "Handles database migrations")
    artifact = generate_artifact(["help with migration"], "migrate", claude_bin=FAKE_CLAUDE)
    assert artifact["name"] == "migrate"
    assert artifact["description"] == "Handles database migrations"
    assert artifact["generated_from"] == 1


def test_generate_artifact_falls_back_when_claude_missing():
    artifact = generate_artifact(["help"], "migrate", claude_bin="/no/such/binary")
    assert artifact["name"] == "migrate"
    assert artifact["description"]


def test_rewrite_artifact_changes_description():
    artifact = generate_artifact(["help"], "migrate", claude_bin="/no/such/binary")
    rewritten = rewrite_artifact(artifact, ["help", "another phrasing"], 0)
    assert rewritten["description"] != artifact["description"]
    assert rewritten["name"] == artifact["name"]


def test_test_generated_skill_pass(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "migrate")
    artifact = {"name": "migrate", "description": "d", "instructions": "i"}
    result = _test_generated_skill(
        artifact, ["help me migrate", "migration please"], [], {}, claude_bin=FAKE_CLAUDE
    )
    assert result["pass"] is True
    assert result["raw_fires"] == 2
    assert result["clean_fires"] == 2
    assert result["demoted"] is False


def test_test_generated_skill_never_fires(monkeypatch):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    artifact = {"name": "migrate", "description": "d", "instructions": "i"}
    result = _test_generated_skill(
        artifact, ["help me migrate"], [], {}, claude_bin=FAKE_CLAUDE
    )
    assert result["pass"] is False
    assert result["raw_fires"] == 0


def test_test_generated_skill_demoted(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "migrate")
    artifact = {"name": "migrate", "description": "x" * 50, "instructions": "i"}
    result = _test_generated_skill(
        artifact, ["help"], [], {}, claude_bin=FAKE_CLAUDE, budget_chars=1
    )
    assert result["demoted"] is True
    assert result["pass"] is False


def test_run_closed_loop_accepts_when_fires(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "migrate")
    result = run_closed_loop(
        "migrate",
        ["help me migrate the db", "migration is failing", "need a migration", "db schema change"],
        str(tmp_path),
        str(tmp_path),
        claude_bin=FAKE_CLAUDE,
    )
    assert result["pass"] is True
    assert result["delivered"] is True
    skill_path = tmp_path / ".claude" / "skills" / "migrate" / "SKILL.md"
    assert skill_path.exists()


def test_run_closed_loop_rejects_and_delivers_nothing_when_never_fires(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    result = run_closed_loop(
        "migrate",
        ["help me migrate the db", "migration is failing", "need a migration", "db schema change"],
        str(tmp_path),
        str(tmp_path),
        max_retries=1,
        claude_bin=FAKE_CLAUDE,
    )
    assert result["pass"] is False
    assert result["delivered"] is False
    skill_path = tmp_path / ".claude" / "skills" / "migrate" / "SKILL.md"
    assert not skill_path.exists()
    assert result["attempts"] == 2


def test_run_closed_loop_memory_entry_single_nesting(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "migrate")
    run_closed_loop(
        "migrate",
        ["help me migrate the db", "migration failing", "need a migration", "db change"],
        str(tmp_path),
        str(tmp_path),
        claude_bin=FAKE_CLAUDE,
    )
    entry_path = tmp_path / ".agentify" / "memory" / "tests" / "migrate.md"
    assert entry_path.exists()
    double_nested = tmp_path / ".agentify" / "memory" / ".agentify" / "memory"
    assert not double_nested.exists()


def test_run_closed_loop_never_modifies_state_triggered(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "check")
    result = run_closed_loop(
        "check",
        ["a", "b", "c", "d"],
        str(tmp_path),
        str(tmp_path),
        claude_bin=FAKE_CLAUDE,
        existing_firing_mode="state",
    )
    assert result["refused"] is True
    assert result["pass"] is False
    assert result["delivered"] is False
    assert not (tmp_path / ".claude").exists()
    assert not (tmp_path / ".agentify").exists()


def test_run_closed_loop_never_fires_recommends_command_fallback(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    result = run_closed_loop(
        "migrate",
        ["help me migrate the db", "migration is failing", "need a migration", "db schema change"],
        str(tmp_path),
        str(tmp_path),
        max_retries=1,
        claude_bin=FAKE_CLAUDE,
    )
    assert result["delivered"] is False
    assert result["fallback"] is not None
    assert result["fallback"]["command"] == "/migrate"
    assert "slash command" in result["fallback"]["recommendation"]
    assert result["fallback_rate"] == 1.0
    assert "generate_vs_hint" in result
    assert isinstance(result["generate_vs_hint"], float)


def test_run_closed_loop_fires_has_no_fallback(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "migrate")
    result = run_closed_loop(
        "migrate",
        ["help me migrate the db", "migration is failing", "need a migration", "db schema change"],
        str(tmp_path),
        str(tmp_path),
        claude_bin=FAKE_CLAUDE,
    )
    assert result["delivered"] is True
    assert result["fallback"] is None
    assert result["fallback_rate"] == 0.0
    assert "generate_vs_hint" in result


def test_run_closed_loop_bounded_retry(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    result = run_closed_loop(
        "migrate",
        ["a", "b", "c", "d"],
        str(tmp_path),
        str(tmp_path),
        max_retries=3,
        claude_bin=FAKE_CLAUDE,
    )
    assert result["attempts"] == 4
    assert result["pass"] is False

import os

from agentify.sandbox import (
    PROBE_FLAGS,
    cleanup_sandbox,
    create_sandbox,
    run_generation,
    run_probe,
)

FAKE_CLAUDE = os.path.join(os.path.dirname(__file__), "fake_claude.py")


def test_create_sandbox_seeds_skill_usage():
    sandbox = create_sandbox(skill_usage={"commit": {"usageCount": 5}})
    try:
        import json

        with open(os.path.join(sandbox["config_dir"], ".claude.json"), encoding="utf-8") as f:
            data = json.load(f)
        assert data["skillUsage"]["commit"]["usageCount"] == 5
    finally:
        cleanup_sandbox(sandbox)


def test_create_sandbox_is_fresh_each_time():
    s1 = create_sandbox()
    s2 = create_sandbox()
    try:
        assert s1["config_dir"] != s2["config_dir"]
        assert s1["scratch_dir"] != s2["scratch_dir"]
    finally:
        cleanup_sandbox(s1)
        cleanup_sandbox(s2)


def test_create_sandbox_writes_project_skills_as_skill_md():
    sandbox = create_sandbox(
        project_skills=[{"name": "commit", "description": "Commits things", "body": "Do it."}]
    )
    try:
        path = os.path.join(sandbox["scratch_dir"], ".claude", "skills", "commit", "SKILL.md")
        assert os.path.exists(path)
        with open(path, encoding="utf-8") as f:
            content = f.read()
        assert "description: Commits things" in content
    finally:
        cleanup_sandbox(sandbox)


def test_create_sandbox_writes_user_skills_under_config_skills():
    sandbox = create_sandbox(
        user_skills=[{"name": "check", "description": "Lints", "body": "Lint."}]
    )
    try:
        path = os.path.join(sandbox["config_dir"], "skills", "check", "SKILL.md")
        assert os.path.exists(path)
    finally:
        cleanup_sandbox(sandbox)


def test_create_sandbox_copies_credentials_if_present(monkeypatch, tmp_path):
    creds = tmp_path / "creds" / ".credentials.json"
    creds.parent.mkdir()
    creds.write_text("{}")
    real_expanduser = os.path.expanduser

    def fake_expanduser(p):
        if p == "~/.claude/.credentials.json":
            return str(creds)
        return real_expanduser(p)

    monkeypatch.setattr("agentify.sandbox.os.path.expanduser", fake_expanduser)
    sandbox = create_sandbox()
    try:
        copied = os.path.join(sandbox["config_dir"], ".credentials.json")
        assert os.path.exists(copied)
    finally:
        cleanup_sandbox(sandbox)


def test_create_sandbox_skips_credentials_gracefully_when_absent(monkeypatch):
    real_expanduser = os.path.expanduser

    def fake_expanduser(p):
        if p == "~/.claude/.credentials.json":
            return "/nonexistent/path/.credentials.json"
        return real_expanduser(p)

    monkeypatch.setattr("agentify.sandbox.os.path.expanduser", fake_expanduser)
    sandbox = create_sandbox()
    try:
        assert not os.path.exists(os.path.join(sandbox["config_dir"], ".credentials.json"))
    finally:
        cleanup_sandbox(sandbox)


def test_probe_flags_match_documented_set():
    assert PROBE_FLAGS == [
        "--allowedTools",
        "Skill",
        "--permission-mode",
        "bypassPermissions",
        "--max-turns",
        "1",
    ]


def test_run_probe_positive_fire(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    monkeypatch.delenv("FAKE_CLAUDE_TOOL", raising=False)
    result = run_probe("commit my changes", claude_bin=FAKE_CLAUDE)
    assert result["fired"] is True
    assert result["skill"] == "commit"
    assert result["skills"] == ["commit"]
    assert result["wall_clock_s"] >= 0


def test_run_probe_negative_no_fire(monkeypatch):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    monkeypatch.delenv("FAKE_CLAUDE_TOOL", raising=False)
    result = run_probe("what's 2+2", claude_bin=FAKE_CLAUDE)
    assert result["fired"] is False
    assert result["skill"] is None
    assert result["skills"] == []


def test_run_probe_collision_matrix_source(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit,check")
    result = run_probe("commit my changes", claude_bin=FAKE_CLAUDE)
    assert result["fired"] is True
    assert result["skills"] == ["commit", "check"]


def test_run_probe_kills_on_first_tool_call(monkeypatch):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    monkeypatch.setenv("FAKE_CLAUDE_TOOL", "Bash")
    monkeypatch.setenv("FAKE_CLAUDE_POST_DELAY", "3")
    result = run_probe("do something", claude_bin=FAKE_CLAUDE, timeout=10)
    assert result["fired"] is False
    assert result["all_tools"] == ["Bash"]
    # proves the process was killed instead of waiting out the 3s post-delay
    assert result["wall_clock_s"] < 2.0


def test_run_probe_seeds_skill_usage(monkeypatch):
    import json

    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    import agentify.sandbox as sandbox_mod

    captured = {}
    real_cleanup = sandbox_mod.cleanup_sandbox

    def spy_cleanup(sandbox):
        config_path = os.path.join(sandbox["config_dir"], ".claude.json")
        with open(config_path, encoding="utf-8") as f:
            captured["config"] = json.load(f)
        real_cleanup(sandbox)

    monkeypatch.setattr(sandbox_mod, "cleanup_sandbox", spy_cleanup)
    result = sandbox_mod.run_probe(
        "hi",
        claude_bin=FAKE_CLAUDE,
        skill_usage={"commit": {"usageCount": 9}},
    )
    assert "wall_clock_s" in result
    assert captured["config"]["skillUsage"]["commit"]["usageCount"] == 9


def test_run_probe_uses_fresh_config_per_call(monkeypatch):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    seen_dirs = []
    real_create = create_sandbox

    def spy(*args, **kwargs):
        sandbox = real_create(*args, **kwargs)
        seen_dirs.append(sandbox["config_dir"])
        return sandbox

    import agentify.sandbox as sandbox_mod

    monkeypatch.setattr(sandbox_mod, "create_sandbox", spy)
    sandbox_mod.run_probe("a", claude_bin=FAKE_CLAUDE)
    sandbox_mod.run_probe("b", claude_bin=FAKE_CLAUDE)
    assert len(seen_dirs) == 2
    assert seen_dirs[0] != seen_dirs[1]


def test_fake_claude_harness_is_used_not_the_real_binary():
    assert os.path.isfile(FAKE_CLAUDE)
    assert FAKE_CLAUDE.endswith("fake_claude.py")


def test_run_generation_returns_text(monkeypatch):
    monkeypatch.setenv("FAKE_CLAUDE_DESCRIPTION", "Handles the thing")
    text = run_generation("describe this skill", claude_bin=FAKE_CLAUDE)
    assert text == "Handles the thing"


def test_run_probe_marks_invocation(monkeypatch, tmp_path):
    mark = tmp_path / "mark.txt"
    monkeypatch.setenv("FAKE_CLAUDE_MARK_FILE", str(mark))
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    run_probe("hi", claude_bin=FAKE_CLAUDE)
    assert mark.exists()


def test_create_sandbox_seeds_mock_user_config():
    mock_config = {
        "API_KEY": "secret-token",
        "pluginConfigs": {
            "test-plugin": {
                "TIMEOUT": 30
            }
        }
    }
    sandbox = create_sandbox(mock_user_config=mock_config)
    try:
        import json
        # check settings.json in config_dir
        with open(os.path.join(sandbox["config_dir"], "settings.json"), encoding="utf-8") as f:
            data = json.load(f)
        assert data["API_KEY"] == "secret-token"

        # check settings.json in scratch_dir/.claude/settings.json
        with open(os.path.join(sandbox["scratch_dir"], ".claude", "settings.json"), encoding="utf-8") as f:
            data_project = json.load(f)
        assert data_project["pluginConfigs"]["test-plugin"]["TIMEOUT"] == 30

        # check mock credentials
        with open(os.path.join(sandbox["config_dir"], ".credentials.json"), encoding="utf-8") as f:
            creds = json.load(f)
        assert creds["API_KEY"] == "secret-token"
    finally:
        cleanup_sandbox(sandbox)


def test_run_probe_injects_env_vars(monkeypatch):
    import agentify.sandbox as sandbox_mod

    original_popen = sandbox_mod.subprocess.Popen
    captured_env = {}

    def spy_popen(cmd, *args, **kwargs):
        captured_env.update(kwargs.get("env", {}))
        return original_popen(cmd, *args, **kwargs)

    monkeypatch.setattr(sandbox_mod.subprocess, "Popen", spy_popen)
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)

    mock_config = {
        "API_KEY": "secret-token",
        "pluginConfigs": {
            "test-plugin": {
                "TIMEOUT": 30
            }
        }
    }

    run_probe("hi", claude_bin=FAKE_CLAUDE, mock_user_config=mock_config)
    assert captured_env.get("CLAUDE_PLUGIN_OPTION_API_KEY") == "secret-token"
    assert captured_env.get("CLAUDE_PLUGIN_OPTION_TIMEOUT") == "30"
    assert captured_env.get("CLAUDE_PLUGIN_OPTION_TEST_PLUGIN_TIMEOUT") == "30"


def test_run_probe_subagent_diagnostics_parsing(monkeypatch):
    import agentify.sandbox as sandbox_mod
    import json

    class MockPopen:
        def __init__(self, *args, **kwargs):
            events = [
                {"type": "SubagentStart"},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "DisallowedTool"}]}},
                {"type": "SubagentStop"}
            ]
            self.stdout = [json.dumps(e) + "\n" for e in events]
            self.stderr = []
        def kill(self):
            pass
        def wait(self, timeout=None):
            pass

    monkeypatch.setattr(sandbox_mod.subprocess, "Popen", MockPopen)

    result = sandbox_mod.run_probe(
        "run subagent",
        claude_bin="claude",
        is_subagent=True,
        disallowed_tools=["DisallowedTool"]
    )

    diagnostics = result.get("subagent_diagnostics", {})
    assert diagnostics["spawned"] is True
    assert diagnostics["terminated_on_time"] is True
    assert diagnostics["stayed_within_constraints"] is False
    assert "DisallowedTool" in diagnostics["disallowed_tools_called"]

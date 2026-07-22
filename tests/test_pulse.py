import json
import os
import subprocess
import tempfile

import pytest

from agentify.pulse import install_pulse_hook, run_pulse, uninstall_pulse_hook


def test_pulse_first_run():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as u:
        msg = run_pulse(d, user_skills_dir=u)
        assert msg == ""


def test_pulse_no_change():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as u:
        run_pulse(d, user_skills_dir=u)
        msg = run_pulse(d, user_skills_dir=u)
        assert msg == ""


def test_pulse_added_skill():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as u:
        run_pulse(d, user_skills_dir=u)
        skill_dir = os.path.join(d, ".claude", "skills", "new-skill")
        os.makedirs(skill_dir)
        with open(os.path.join(skill_dir, "SKILL.md"), "w") as f:
            f.write("# new-skill\n")
        msg = run_pulse(d, user_skills_dir=u)
        assert "New skills detected" in msg
        assert "new-skill" in msg


def test_pulse_added_skill_in_user_dir():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as u:
        run_pulse(d, user_skills_dir=u)
        skill_dir = os.path.join(u, "user-added-skill")
        os.makedirs(skill_dir)
        with open(os.path.join(skill_dir, "SKILL.md"), "w") as f:
            f.write("# user-added-skill\n")
        msg = run_pulse(d, user_skills_dir=u)
        assert "user-added-skill" in msg


def test_pulse_snapshot_is_created():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as u:
        run_pulse(d, user_skills_dir=u)
        snapshot = os.path.join(d, ".agentify", "inventory_snapshot.json")
        assert os.path.exists(snapshot)


def test_pulse_never_spawns_claude(monkeypatch):
    def _boom(*args, **kwargs):
        raise AssertionError("run_pulse must never spawn a subprocess")

    monkeypatch.setattr(subprocess, "run", _boom)
    monkeypatch.setattr(subprocess, "Popen", _boom)
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as u:
        run_pulse(d, user_skills_dir=u)
        skill_dir = os.path.join(d, ".claude", "skills", "new-skill")
        os.makedirs(skill_dir)
        with open(os.path.join(skill_dir, "SKILL.md"), "w") as f:
            f.write("# new-skill\n")
        run_pulse(d, user_skills_dir=u)


def test_pulse_does_not_touch_project_tree_outside_agentify(tmp_path):
    project_dir = tmp_path / "project"
    project_dir.mkdir()
    (project_dir / "README.md").write_text("hello world\n")
    src_dir = project_dir / "src"
    src_dir.mkdir()
    (src_dir / "app.py").write_text("print('hi')\n")

    before = {
        str(p): p.read_bytes()
        for p in project_dir.rglob("*")
        if p.is_file()
    }

    user_dir = tmp_path / "user_skills"
    user_dir.mkdir()
    run_pulse(str(project_dir), user_skills_dir=str(user_dir))

    for path, content in before.items():
        assert os.path.exists(path)
        with open(path, "rb") as f:
            assert f.read() == content

    for p in project_dir.rglob("*"):
        if p.is_file() and str(p) not in before:
            assert ".agentify" in p.parts


def _read_settings(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def test_enable_disable_project_scope_round_trips_settings(tmp_path):
    project_dir = tmp_path
    settings_path = project_dir / ".claude"
    settings_path.mkdir()
    settings_file = settings_path / "settings.json"
    original = json.dumps({"model": "opus"}, indent=2, sort_keys=True) + "\n"
    settings_file.write_text(original)

    install_pulse_hook(scope="project", project_dir=str(project_dir))
    assert "hooks" in json.loads(settings_file.read_text())

    uninstall_pulse_hook(scope="project", project_dir=str(project_dir))
    assert settings_file.read_text() == original


def test_enable_disable_project_scope_from_absent_file(tmp_path):
    project_dir = tmp_path
    settings_file = project_dir / ".claude" / "settings.json"

    install_pulse_hook(scope="project", project_dir=str(project_dir))
    assert settings_file.exists()

    uninstall_pulse_hook(scope="project", project_dir=str(project_dir))
    assert not settings_file.exists()


def test_enable_idempotent(tmp_path):
    project_dir = tmp_path
    install_pulse_hook(scope="project", project_dir=str(project_dir))
    settings_file = project_dir / ".claude" / "settings.json"
    first = settings_file.read_text()
    install_pulse_hook(scope="project", project_dir=str(project_dir))
    assert settings_file.read_text() == first


def test_disable_never_installed_is_noop(tmp_path):
    project_dir = tmp_path
    msg = uninstall_pulse_hook(scope="project", project_dir=str(project_dir))
    assert "No pulse hook" in msg
    assert not (project_dir / ".claude" / "settings.json").exists()


def test_enable_disable_never_clobbers_unrelated_keys(tmp_path):
    project_dir = tmp_path
    settings_path = project_dir / ".claude"
    settings_path.mkdir()
    settings_file = settings_path / "settings.json"
    settings_file.write_text(
        json.dumps(
            {
                "model": "opus",
                "hooks": {
                    "PreToolUse": [
                        {"hooks": [{"type": "command", "command": "echo hi"}]}
                    ]
                },
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )

    install_pulse_hook(scope="project", project_dir=str(project_dir))
    data = json.loads(settings_file.read_text())
    assert data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "echo hi"
    assert data["model"] == "opus"

    uninstall_pulse_hook(scope="project", project_dir=str(project_dir))
    data = json.loads(settings_file.read_text())
    assert data["hooks"]["PreToolUse"][0]["hooks"][0]["command"] == "echo hi"
    assert "SessionStart" not in data["hooks"]


def test_enable_disable_user_scope_overridable(tmp_path, monkeypatch):
    user_settings = tmp_path / "user-settings.json"
    monkeypatch.setenv("AGENTIFY_USER_SETTINGS_PATH", str(user_settings))

    install_pulse_hook(scope="user", project_dir=str(tmp_path))
    assert user_settings.exists()
    data = json.loads(user_settings.read_text())
    assert data["hooks"]["SessionStart"]

    uninstall_pulse_hook(scope="user", project_dir=str(tmp_path))
    assert not user_settings.exists()


def test_install_pulse_hook_unknown_scope_raises(tmp_path):
    with pytest.raises(ValueError):
        install_pulse_hook(scope="bogus", project_dir=str(tmp_path))


def test_enable_disable_local_scope_round_trips(tmp_path):
    project_dir = tmp_path
    settings_file = project_dir / ".claude" / "settings.local.json"

    msg = install_pulse_hook(scope="local", project_dir=str(project_dir))
    assert settings_file.exists()
    assert "local" in msg
    data = json.loads(settings_file.read_text())
    assert data["hooks"]["SessionStart"]

    uninstall_pulse_hook(scope="local", project_dir=str(project_dir))
    assert not settings_file.exists()


def test_enable_local_scope_does_not_touch_project_settings(tmp_path):
    project_dir = tmp_path
    project_settings = project_dir / ".claude" / "settings.json"
    project_settings.parent.mkdir(parents=True, exist_ok=True)
    original = json.dumps({"model": "opus"}, indent=2, sort_keys=True) + "\n"
    project_settings.write_text(original)

    install_pulse_hook(scope="local", project_dir=str(project_dir))
    assert project_settings.read_text() == original
    assert (project_dir / ".claude" / "settings.local.json").exists()

    uninstall_pulse_hook(scope="local", project_dir=str(project_dir))
    assert project_settings.read_text() == original


def test_enable_local_scope_idempotent_and_never_clobbers(tmp_path):
    project_dir = tmp_path
    settings_file = project_dir / ".claude" / "settings.local.json"
    settings_file.parent.mkdir(parents=True, exist_ok=True)
    settings_file.write_text(
        json.dumps({"permissions": {"allow": ["Bash"]}}, indent=2, sort_keys=True)
        + "\n"
    )

    install_pulse_hook(scope="local", project_dir=str(project_dir))
    first = settings_file.read_text()
    data = json.loads(first)
    assert data["permissions"]["allow"] == ["Bash"]

    install_pulse_hook(scope="local", project_dir=str(project_dir))
    assert settings_file.read_text() == first

    uninstall_pulse_hook(scope="local", project_dir=str(project_dir))
    data = json.loads(settings_file.read_text())
    assert data["permissions"]["allow"] == ["Bash"]
    assert "hooks" not in data


def test_pulse_project_scope_ignores_host_user_dir(tmp_path):
    project_dir = tmp_path / "project"
    user_dir = tmp_path / "user"
    project_dir.mkdir()
    user_dir.mkdir()

    run_pulse(str(project_dir), user_skills_dir=str(user_dir), scope="project")

    skill_dir = user_dir / "host-only-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("# host-only-skill\n")

    msg = run_pulse(str(project_dir), user_skills_dir=str(user_dir), scope="project")
    assert msg == ""


def test_pulse_all_scope_still_detects_user_dir_skill(tmp_path):
    project_dir = tmp_path / "project"
    user_dir = tmp_path / "user"
    project_dir.mkdir()
    user_dir.mkdir()

    run_pulse(str(project_dir), user_skills_dir=str(user_dir), scope="all")

    skill_dir = user_dir / "host-skill"
    skill_dir.mkdir()
    (skill_dir / "SKILL.md").write_text("# host-skill\n")

    msg = run_pulse(str(project_dir), user_skills_dir=str(user_dir), scope="all")
    assert "host-skill" in msg


def test_run_pulse_unknown_scope_raises(tmp_path):
    with pytest.raises(ValueError):
        run_pulse(str(tmp_path), scope="bogus")

import json
import os
import tempfile
import sys
import pytest
from agentify.plugin_lint import lint_plugin


def test_lint_no_manifest():
    with tempfile.TemporaryDirectory() as d:
        errors = lint_plugin(d)
        assert len(errors) == 1
        assert "No plugin.json or .claude-plugin/plugin.json found" in errors[0]


def test_lint_invalid_json():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "plugin.json"), "w", encoding="utf-8") as f:
            f.write("{invalid-json}")
        errors = lint_plugin(d)
        assert len(errors) == 1
        assert "Invalid JSON structure" in errors[0]


def test_lint_invalid_types():
    with tempfile.TemporaryDirectory() as d:
        with open(os.path.join(d, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": 123, "version": ["1.0.0"]}, f)
        errors = lint_plugin(d)
        assert len(errors) == 2
        assert "Field 'name' must be a string" in errors
        assert "Field 'version' must be a string" in errors


def test_lint_path_correctness():
    with tempfile.TemporaryDirectory() as d:
        # TIMEOUT should not warn, but script must start with './' or be absolute
        manifest = {
            "name": "my-plugin",
            "hooks": [
                {"event": "SessionStart", "script": "hooks/start.sh"}, # bad: should start with './'
                {"event": "PostToolUse", "script": "./hooks/post.sh"} # good prefix, but doesn't exist
            ]
        }
        with open(os.path.join(d, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f)

        errors = lint_plugin(d)
        assert any("Relative path 'hooks/start.sh'" in e and "must start with './'" in e for e in errors)
        assert any("Path './hooks/post.sh'" in e and "does not exist on disk" in e for e in errors)


def test_lint_directory_structure_warnings():
    with tempfile.TemporaryDirectory() as d:
        # Create .claude-plugin/skills
        os.makedirs(os.path.join(d, ".claude-plugin", "skills"))
        with open(os.path.join(d, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump({"name": "test"}, f)

        errors = lint_plugin(d)
        expected_msg = "Directory structure error: 'skills/' directory should be placed at the plugin root"
        assert any(expected_msg in e for e in errors)


def test_lint_hook_permissions(monkeypatch):
    if sys.platform == "win32":
        pytest.skip("Chmod and executable permissions are unix-specific")

    with tempfile.TemporaryDirectory() as d:
        hooks_dir = os.path.join(d, "hooks")
        os.makedirs(hooks_dir)
        script_path = os.path.join(hooks_dir, "start.sh")
        with open(script_path, "w", encoding="utf-8") as f:
            f.write("#!/bin/bash\necho 123")
        os.chmod(script_path, 0o644) # non-executable

        manifest = {
            "name": "test",
            "hooks": [
                {"event": "SessionStart", "script": "./hooks/start.sh"}
            ]
        }
        with open(os.path.join(d, "plugin.json"), "w", encoding="utf-8") as f:
            json.dump(manifest, f)

        errors = lint_plugin(d)
        assert any("is not executable" in e for e in errors)

        # now make it executable
        os.chmod(script_path, 0o755)
        errors2 = lint_plugin(d)
        assert not any("is not executable" in e for e in errors2)

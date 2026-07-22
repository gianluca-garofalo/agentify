import json
import os
import tempfile

from agentify import suggest
from agentify.memory.store import read_entry, write_entry
from agentify.suggest import (
    collect_openers,
    is_synthetic,
    build_suggest_prompt,
    record_proposal,
    run_suggest,
    _slugify,
)


CORPUS_DIR = os.path.join(os.path.dirname(__file__), "fixtures", "corpus")
FAKE_CLAUDE = os.path.join(os.path.dirname(__file__), "fake_claude.py")


def test_is_synthetic_empty():
    assert is_synthetic("")


def test_is_synthetic_yes_no():
    assert is_synthetic("yes")
    assert is_synthetic("ok")
    assert is_synthetic("thanks")


def test_is_synthetic_normal():
    assert not is_synthetic("commit my changes")
    assert not is_synthetic("how do I deploy this?")


def test_collect_openers():
    openers = collect_openers(CORPUS_DIR)
    assert len(openers) > 0
    assert all("text" in o for o in openers)


def test_build_suggest_prompt():
    prompt = build_suggest_prompt(
        openers=[{"session_id": "s1", "text": "commit my changes"}],
        inventory_entries=[{"id": "inventory/native", "body": "CLI flags"}],
        proposals=[{"id": "proposals/test", "status": "rejected", "body": "old proposal"}],
    )
    assert "commit my changes" in prompt
    assert "CLI flags" in prompt
    assert "old proposal" in prompt


def test_record_proposal():
    with tempfile.TemporaryDirectory() as d:
        memory_dir = os.path.join(d, ".agentify", "memory")
        os.makedirs(os.path.join(memory_dir, "proposals"))
        path = record_proposal(
            memory_dir,
            "Test pattern",
            "hint",
            ["evidence message"],
            "use --flag instead",
        )
        assert os.path.exists(path)


def test_slugify():
    assert _slugify("Test Pattern!") == "test-pattern"
    assert _slugify("  Hello World  ") == "hello-world"


def test_dev_session_exclude_cwd_never_targets_analyzed_project(tmp_path):
    assert suggest.dev_session_exclude_cwd(str(tmp_path)) != os.path.abspath(str(tmp_path))


def test_suggest_offline_when_claude_missing():
    result = run_suggest(
        CORPUS_DIR,
        tempfile.mkdtemp(),
        claude_bin="/nonexistent/claude-bin-xyz",
    )
    assert result["openers_count"] > 0
    assert result["offline"] is True
    assert "not found" in result["offline_reason"]
    assert result["candidates"] == []


def test_suggest_not_offline_with_working_claude(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_DESCRIPTION", json.dumps({"candidates": []}))
    result = run_suggest(CORPUS_DIR, str(tmp_path), claude_bin=FAKE_CLAUDE)
    assert result["offline"] is False
    assert result["offline_reason"] is None


def test_rejected_proposal_never_reproposed(monkeypatch, tmp_path):
    project_dir = str(tmp_path)
    candidates = [{
        "pattern": "Deploy the app",
        "branch": "generate",
        "evidence": ["deploy now"],
        "suggestion": "make a deploy skill",
    }]
    payload = json.dumps({"candidates": candidates})
    monkeypatch.setattr(suggest, "_call_claude_suggest", lambda prompt, claude_bin="claude": (payload, None))
    monkeypatch.setattr(
        suggest,
        "collect_openers",
        lambda *a, **k: [{"session_id": "s1", "text": "deploy now", "cwd": "", "timestamp": ""}],
    )

    result1 = run_suggest("unused-corpus", project_dir, interactive=False)
    assert len(result1["candidates"]) == 1

    slug = _slugify("Deploy the app"[:40])
    entry_id = f"proposals/{slug}"
    entry_path = os.path.join(project_dir, ".agentify", "memory", "proposals", f"{slug}.md")
    assert os.path.exists(entry_path)

    write_entry(
        project_dir, entry_id, "proposal", "rejected by the user",
        status="rejected", sources=[{"session": "", "line": 0}],
    )

    result2 = run_suggest("unused-corpus", project_dir, interactive=False)
    assert len(result2["candidates"]) == 1

    entry = read_entry(project_dir, entry_id)
    assert entry["status"] == "rejected"

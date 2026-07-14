import os
import tempfile

from agentify.suggest import (
    collect_openers,
    is_synthetic,
    build_suggest_prompt,
    record_proposal,
    _slugify,
)


CORPUS_DIR = os.path.join(os.path.dirname(__file__), "fixtures", "corpus")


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

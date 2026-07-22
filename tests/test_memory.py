import os
import tempfile

import pytest

from agentify.memory.store import (
    ensure_dirs,
    list_entries,
    read_entry,
    rebuild_index,
    write_entry,
    write_inventory_entry,
    write_suppression_entry,
    write_vocabulary_entry,
    find_wikilinks,
)
from agentify.memory.lint import lint
from agentify.memory.secrets import scan_text, redact_text, is_safe_to_write


def test_ensure_dirs():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        root = os.path.join(d, ".agentify", "memory")
        assert os.path.isdir(root)
        assert os.path.isdir(os.path.join(root, "proposals"))
        assert os.path.isdir(os.path.join(root, "vocabulary"))
        assert os.path.isdir(os.path.join(root, "inventory"))
        assert os.path.isdir(os.path.join(root, "tests"))
        assert os.path.isdir(os.path.join(root, "decisions"))
        assert os.path.isdir(os.path.join(root, "suppressions"))


def test_write_and_read_entry():
    with tempfile.TemporaryDirectory() as d:
        path = write_entry(
            d,
            "proposals/test-proposal",
            "proposal",
            "This is a test proposal.",
            status="open",
            sources=[{"session": "abc123", "line": 5}],
        )
        assert os.path.exists(path)
        entry = read_entry(d, "proposals/test-proposal")
        assert entry is not None
        assert entry["type"] == "proposal"
        assert entry["status"] == "open"
        assert "test proposal" in entry["body"]


def test_rebuild_index():
    with tempfile.TemporaryDirectory() as d:
        write_entry(d, "proposals/test", "proposal", "A proposal", status="open")
        idx = rebuild_index(d)
        assert os.path.exists(idx)
        with open(idx) as f:
            content = f.read()
        assert "proposals/test" in content


def test_list_entries():
    with tempfile.TemporaryDirectory() as d:
        write_entry(d, "proposals/a", "proposal", "First", status="open")
        write_entry(d, "vocabulary/b", "vocabulary", "Second")
        entries = list_entries(d)
        assert len(entries) == 2


def test_find_wikilinks():
    body = "See [[proposals/other]] and [[decisions/something]]"
    links = find_wikilinks(body)
    assert len(links) == 2
    assert "proposals/other" in links
    assert "decisions/something" in links


def test_lint_clean():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "proposals/test", "proposal", "Test proposal",
            status="open", sources=[{"session": "abc"}],
        )
        rebuild_index(d)
        errors = lint(d)
        assert len(errors) == 0


def test_lint_missing_provenance():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(d, "proposals/test", "proposal", "Test", status="open")
        rebuild_index(d)
        errors = lint(d)
        provenance_errors = [e for e in errors if "provenance" in e]
        assert len(provenance_errors) > 0


def test_lint_broken_link():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "proposals/test", "proposal",
            "See [[nonexistent/entry]]",
            status="open", sources=[{"session": "abc"}],
        )
        rebuild_index(d)
        errors = lint(d)
        link_errors = [e for e in errors if "Broken link" in e]
        assert len(link_errors) == 1


def test_secrets_scan_api_key():
    text = "API_KEY=sk-abc123def456ghi789jkl"
    findings = scan_text(text)
    assert len(findings) > 0


def test_secrets_redact():
    text = "token=ghp_abc123def456ghi789jkl1234567890abc"
    redacted = redact_text(text)
    assert "[REDACTED]" in redacted
    assert "ghp_" not in redacted


def test_secrets_is_safe():
    assert is_safe_to_write("hello world")
    assert not is_safe_to_write("secret=sk-Abc123DEF456ghi789JKLmno")


def test_secrets_redact_aws_key():
    text = "AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"
    redacted = redact_text(text)
    assert "[REDACTED]" in redacted
    assert "AKIAIOSFODNN7EXAMPLE" not in redacted


def test_secrets_redact_github_token_full_span():
    token = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
    text = f"token={token}"
    redacted = redact_text(text)
    assert "[REDACTED]" in redacted
    assert token not in redacted
    assert "ghp_" not in redacted


def test_secrets_redact_pem_private_key():
    text = (
        "-----BEGIN RSA PRIVATE KEY-----\n"
        "MIIEpAIBAAKCAQEA1c7+9z5Pad7OejecsQ0bu3aumnAxuNbiZ2b2LZuJEr5RwT9j\n"
        "-----END RSA PRIVATE KEY-----"
    )
    redacted = redact_text(text)
    assert "BEGIN RSA PRIVATE KEY" not in redacted
    assert "[REDACTED]" in redacted


def test_secrets_prose_not_over_redacted():
    text = "The quick brown fox jumps over the lazy dog and runs to the store."
    assert redact_text(text) == text
    assert is_safe_to_write(text)


def test_dangling_link_not_flagged():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "proposals/test", "proposal",
            "See [[yet-to-be-written]]",
            status="open", sources=[{"session": "abc"}],
        )
        rebuild_index(d)
        errors = lint(d)
        link_errors = [e for e in errors if "Broken link" in e]
        assert len(link_errors) == 1


def test_lint_stale_reference():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "tests/phantom", "test", "Test for a skill",
            status="open", sources=[{"session": "abc"}],
            extra={"skill": "phantom-skill-xyz-does-not-exist"},
        )
        rebuild_index(d)
        errors = lint(d)
        stale = [e for e in errors if "Stale reference" in e]
        assert len(stale) == 1


def test_lint_stale_reference_not_flagged_when_skill_exists():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        skill_dir = os.path.join(d, ".claude", "skills", "real-skill")
        os.makedirs(skill_dir)
        with open(os.path.join(skill_dir, "SKILL.md"), "w") as f:
            f.write("# real-skill\n")
        write_entry(
            d, "tests/real", "test", "Test for a skill",
            status="open", sources=[{"session": "abc"}],
            extra={"skill": "real-skill"},
        )
        rebuild_index(d)
        errors = lint(d)
        stale = [e for e in errors if "Stale reference" in e]
        assert len(stale) == 0


def test_lint_contradiction():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "proposals/worktree-a", "proposal",
            "# Use worktrees\nAccepted.",
            status="accepted", sources=[{"session": "abc"}],
        )
        write_entry(
            d, "proposals/worktree-b", "proposal",
            "# Use worktrees\nRejected.",
            status="rejected", sources=[{"session": "def"}],
        )
        rebuild_index(d)
        errors = lint(d)
        contradictions = [e for e in errors if "Contradiction" in e]
        assert len(contradictions) == 1


def test_lint_fix_never_resolves_contradictions():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "proposals/worktree-a", "proposal",
            "# Use worktrees\nAccepted.",
            status="accepted", sources=[{"session": "abc"}],
        )
        write_entry(
            d, "proposals/worktree-b", "proposal",
            "# Use worktrees\nRejected.",
            status="rejected", sources=[{"session": "def"}],
        )
        rebuild_index(d)
        errors = lint(d, fix=True)
        contradictions = [e for e in errors if "Contradiction" in e]
        assert len(contradictions) == 1


def test_write_entry_redacts_body_on_disk():
    with tempfile.TemporaryDirectory() as d:
        path = write_entry(
            d, "proposals/leaky", "proposal",
            "token=ghp_abcdefghijklmnopqrstuvwxyz0123456789",
            status="open", sources=[{"session": "abc"}],
        )
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        assert "ghp_abcdefghijklmnopqrstuvwxyz0123456789" not in raw
        assert "[REDACTED]" in raw


def test_write_entry_redacts_extra_evidence():
    with tempfile.TemporaryDirectory() as d:
        path = write_entry(
            d, "proposals/leaky-extra", "proposal", "Body text",
            status="open", sources=[{"session": "abc"}],
            extra={"evidence": ["AWS_ACCESS_KEY_ID=AKIAIOSFODNN7EXAMPLE"]},
        )
        with open(path, encoding="utf-8") as f:
            raw = f.read()
        assert "AKIAIOSFODNN7EXAMPLE" not in raw


def test_write_inventory_entry_valid_and_sourced():
    with tempfile.TemporaryDirectory() as d:
        path = write_inventory_entry(
            d, "native-flags", "Known native CLI flags: --worktree",
            sources=[{"session": "abc123", "line": 1}],
        )
        assert os.path.exists(path)
        entry = read_entry(d, "inventory/native-flags")
        assert entry is not None
        assert entry["type"] == "inventory"
        assert entry["sources"]


def test_write_inventory_entry_requires_sources():
    with tempfile.TemporaryDirectory() as d:
        with pytest.raises(ValueError):
            write_inventory_entry(d, "native-flags", "body", sources=[])


def test_write_vocabulary_entry_valid_and_sourced():
    with tempfile.TemporaryDirectory() as d:
        path = write_vocabulary_entry(
            d, "how-i-ask-for-commits", "The user says 'ship it'.",
            sources=[{"session": "abc123", "line": 4}],
        )
        assert os.path.exists(path)
        entry = read_entry(d, "vocabulary/how-i-ask-for-commits")
        assert entry is not None
        assert entry["type"] == "vocabulary"
        assert entry["sources"]


def test_write_vocabulary_entry_requires_sources():
    with tempfile.TemporaryDirectory() as d:
        with pytest.raises(ValueError):
            write_vocabulary_entry(d, "how-i-ask", "body", sources=None)


def test_write_entry_keeps_index_in_sync_no_manual_rebuild():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "tests/some-skill", "test", "Fired successfully",
            status="open", sources=[{"session": "abc"}],
        )
        errors = lint(d)
        orphans = [e for e in errors if "Orphan" in e]
        assert orphans == []


def test_write_suppression_entry_valid_and_sourced():
    with tempfile.TemporaryDirectory() as d:
        path = write_suppression_entry(
            d, "commit-helper-suppressed",
            "Suppressing commit-helper: fires unprompted on unrelated tasks.",
            sources=[{"session": "abc123", "line": 2}],
            skill="commit-helper",
            override=False,
            reason="fires unprompted on unrelated tasks",
        )
        assert os.path.exists(path)
        entry = read_entry(d, "suppressions/commit-helper-suppressed")
        assert entry is not None
        assert entry["type"] == "suppression"
        assert entry["sources"]
        assert entry["extra"]["skill"] == "commit-helper"
        assert entry["extra"]["override"] is False
        assert entry["extra"]["reason"] == "fires unprompted on unrelated tasks"


def test_write_suppression_entry_requires_sources():
    with tempfile.TemporaryDirectory() as d:
        with pytest.raises(ValueError):
            write_suppression_entry(
                d, "x", "body", sources=[],
                skill="s", override=False, reason="r",
            )


def test_write_entry_update_index_false_skips_rebuild():
    with tempfile.TemporaryDirectory() as d:
        ensure_dirs(d)
        write_entry(
            d, "tests/no-index", "test", "Fired",
            status="open", sources=[{"session": "abc"}],
            update_index=False,
        )
        index_path = os.path.join(d, ".agentify", "memory", "MEMORY.md")
        assert not os.path.exists(index_path)

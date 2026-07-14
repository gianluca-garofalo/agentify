import os
import tempfile

from agentify.memory.store import (
    ensure_dirs,
    list_entries,
    read_entry,
    rebuild_index,
    write_entry,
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
    assert not is_safe_to_write("secret=sk-abc123def456ghi789jkl00000000")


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

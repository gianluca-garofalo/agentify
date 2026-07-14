import os
import tempfile

from agentify.transcripts import (
    collect_attributions,
    get_coverage_window,
    iter_transcripts,
    deduplicate_spans,
)


CORPUS_DIR = os.path.join(os.path.dirname(__file__), "fixtures", "corpus")


def test_iter_transcripts_returns_entries():
    entries = list(iter_transcripts(CORPUS_DIR))
    assert len(entries) > 0
    assert all("session_id" in e for e in entries)
    assert all("cwd" in e for e in entries)


def test_collect_attributions():
    attrs = collect_attributions(CORPUS_DIR)
    assert "commit" in attrs
    assert "check" in attrs
    assert "run" in attrs


def test_exclude_cwd():
    attrs = collect_attributions(CORPUS_DIR, exclude_cwd="/home/user/project")
    assert "commit" not in attrs
    assert "check" not in attrs
    assert "run" in attrs


def test_get_coverage_window():
    window = get_coverage_window(CORPUS_DIR)
    assert "from" in window
    assert "to" in window
    assert window["sessions"] >= 2


def test_deduplicate_spans():
    records = [
        {"session_id": "s1", "timestamp": "t1"},
        {"session_id": "s1", "timestamp": "t1"},
        {"session_id": "s1", "timestamp": "t2"},
    ]
    result = deduplicate_spans(records)
    assert len(result) == 2


def test_empty_corpus():
    with tempfile.TemporaryDirectory() as d:
        entries = list(iter_transcripts(d))
        assert entries == []

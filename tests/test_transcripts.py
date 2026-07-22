import json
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


def test_iter_transcripts_entries_carry_position_index():
    # A2-1: classify.py resolves a fire's position by identity/index, not
    # timestamp-equality, so each parsed entry must carry its own ordinal
    # position within the session (post cwd-exclusion filtering).
    entries = list(iter_transcripts(CORPUS_DIR))
    by_session = {}
    for e in entries:
        by_session.setdefault(e["session_id"], []).append(e)
    for session_entries in by_session.values():
        assert [e["index"] for e in session_entries] == list(range(len(session_entries)))


def test_collect_attributions_records_carry_index():
    attrs = collect_attributions(CORPUS_DIR)
    for records in attrs.values():
        assert all("index" in r for r in records)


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


def test_deduplicate_spans_distinct_empty_timestamps_not_collapsed():
    records = [
        {"session_id": "s1", "timestamp": "", "index": 0},
        {"session_id": "s1", "timestamp": "", "index": 1},
    ]
    result = deduplicate_spans(records)
    assert len(result) == 2


def test_deduplicate_spans_exact_duplicate_empty_timestamp_collapses():
    records = [
        {"session_id": "s1", "timestamp": "", "index": 0},
        {"session_id": "s1", "timestamp": "", "index": 0},
    ]
    result = deduplicate_spans(records)
    assert len(result) == 1


def test_collect_attributions_distinct_empty_timestamp_fires_not_collapsed():
    with tempfile.TemporaryDirectory() as d:
        session_path = os.path.join(d, "empty-ts-session.jsonl")
        record = {
            "type": "assistant",
            "role": "assistant",
            "cwd": "/home/user/dup",
            "timestamp": "",
            "attributionSkills": [{"skill": "commit"}],
        }
        with open(session_path, "w") as f:
            f.write(json.dumps(record) + "\n")
            f.write(json.dumps(record) + "\n")
        attrs = collect_attributions(d)
        assert len(attrs["commit"]) == 2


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


def test_collect_attributions_dedupes_spans():
    with tempfile.TemporaryDirectory() as d:
        session_path = os.path.join(d, "dup-session.jsonl")
        line = json.dumps(
            {
                "type": "assistant",
                "role": "assistant",
                "cwd": "/home/user/dup",
                "timestamp": "2026-07-01T00:00:00Z",
                "attributionSkills": [{"skill": "commit"}],
            }
        )
        with open(session_path, "w") as f:
            # same span (session_id + timestamp) appears twice in the raw
            # transcript; a single firing must not be counted twice.
            f.write(line + "\n")
            f.write(line + "\n")
        attrs = collect_attributions(d)
        assert len(attrs["commit"]) == 1


def test_exclude_cwd_does_not_match_sibling_prefix():
    with tempfile.TemporaryDirectory() as d:
        for suffix, skill in (("project", "commit"), ("project-other", "check")):
            path = os.path.join(d, f"{suffix}.jsonl")
            with open(path, "w") as f:
                f.write(
                    json.dumps(
                        {
                            "type": "assistant",
                            "role": "assistant",
                            "cwd": f"/home/user/{suffix}",
                            "timestamp": "2026-07-01T00:00:00Z",
                            "attributionSkills": [{"skill": skill}],
                        }
                    )
                    + "\n"
                )
        attrs = collect_attributions(d, exclude_cwd="/home/user/project")
        assert "commit" not in attrs
        # a naive substring match would wrongly exclude this sibling dir too
        assert "check" in attrs


def test_empty_corpus():
    with tempfile.TemporaryDirectory() as d:
        entries = list(iter_transcripts(d))
        assert entries == []

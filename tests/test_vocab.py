import tempfile

from agentify.memory.store import list_entries
from agentify.memory.vocab import load_vocabulary, mine_vocabulary


def _session(session_id, messages):
    return {"session_id": session_id, "messages": messages}


def test_mine_vocabulary_writes_sourced_entries():
    with tempfile.TemporaryDirectory() as d:
        sessions = [
            _session(
                "s1",
                [
                    {
                        "role": "user",
                        "content": "please help me tidy up the commit history",
                        "timestamp": "2026-01-01T00:00:00Z",
                    },
                ],
            )
        ]
        written = mine_vocabulary(sessions, d)
        assert written == ["please help me tidy up the commit history"]
        entries = list_entries(d, entry_type="vocabulary")
        assert len(entries) == 1
        assert entries[0]["sources"] == [
            {"session": "s1", "message": 0, "timestamp": "2026-01-01T00:00:00Z"}
        ]


def test_mine_vocabulary_deduplicates_repeated_phrasings():
    with tempfile.TemporaryDirectory() as d:
        sessions = [
            _session(
                "s1",
                [
                    {"role": "user", "content": "ship it please", "timestamp": ""},
                ],
            ),
            _session(
                "s2",
                [
                    {"role": "user", "content": "ship it please", "timestamp": ""},
                ],
            ),
        ]
        written = mine_vocabulary(sessions, d)
        assert written == ["ship it please"]


def test_mine_vocabulary_tags_skill_from_following_fire():
    with tempfile.TemporaryDirectory() as d:
        sessions = [
            _session(
                "s1",
                [
                    {
                        "role": "user",
                        "content": "clean up my commits before I push",
                        "timestamp": "",
                    },
                    {
                        "role": "assistant",
                        "content": "",
                        "timestamp": "",
                        "attributionSkills": [{"skill": "commit-helper"}],
                    },
                ],
            )
        ]
        mine_vocabulary(sessions, d)
        tagged = load_vocabulary(d, skill_name="commit-helper")
        assert tagged == ["clean up my commits before I push"]
        other = load_vocabulary(d, skill_name="unrelated-skill")
        assert other == []


def test_load_vocabulary_returns_all_when_skill_none():
    with tempfile.TemporaryDirectory() as d:
        sessions = [
            _session(
                "s1",
                [{"role": "user", "content": "let's write some tests", "timestamp": ""}],
            )
        ]
        mine_vocabulary(sessions, d)
        assert load_vocabulary(d) == ["let's write some tests"]


def test_mine_vocabulary_empty_corpus():
    with tempfile.TemporaryDirectory() as d:
        written = mine_vocabulary([], d)
        assert written == []
        assert load_vocabulary(d) == []


def test_mine_vocabulary_redacts_secret_before_write():
    with tempfile.TemporaryDirectory() as d:
        secret = "ghp_abcdefghijklmnopqrstuvwxyz0123456789"
        sessions = [
            _session(
                "s1",
                [
                    {
                        "role": "user",
                        "content": f"use this token {secret} to deploy",
                        "timestamp": "",
                    }
                ],
            )
        ]
        written = mine_vocabulary(sessions, d)
        assert secret not in written[0]
        assert "[REDACTED]" in written[0]
        entries = list_entries(d, entry_type="vocabulary")
        assert secret not in entries[0]["body"]

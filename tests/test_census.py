import json
import os
import tempfile

from agentify.census.inventory import (
    compute_listing_budget_rank,
    enumerate_project_skills,
    read_settings_precedence,
)
from agentify.census.usage import merge_skill_usage
from agentify.census.report import build_census, render_status_text, status_json


FIXTURES = os.path.join(os.path.dirname(__file__), "fixtures")


def test_enumerate_project_skills():
    with tempfile.TemporaryDirectory() as d:
        skill_dir = os.path.join(d, ".claude", "skills", "test-skill")
        os.makedirs(skill_dir)
        with open(os.path.join(skill_dir, "SKILL.md"), "w") as f:
            f.write("---\nname: test-skill\n---\n")
        skills = enumerate_project_skills(d)
        assert len(skills) == 1
        assert skills[0]["name"] == "test-skill"
        assert skills[0]["source"] == "project"


def test_read_settings_precedence():
    settings = read_settings_precedence(FIXTURES)
    assert isinstance(settings, dict)


def test_compute_listing_budget():
    skills = [
        {"name": "skill-a", "source": "project"},
        {"name": "skill-b", "source": "project"},
    ]
    usage = {"skill-a": {"usageCount": 5}}
    budget = compute_listing_budget_rank(skills, usage)
    assert "chars_used" in budget
    assert "budget_chars" in budget
    assert "mode" in budget


def test_merge_skill_usage():
    raw = {
        "claude-devkit:commit": {"usageCount": 9, "lastUsedAt": "2026-07-14"},
        "commit": {"usageCount": 7, "lastUsedAt": "2026-07-10"},
    }
    merged = merge_skill_usage(raw, ["commit", "check"])
    assert "commit" in merged
    assert merged["commit"]["usageCount"] == 16


def test_build_census():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "test", "source": "project", "path": "/tmp/test/SKILL.md"}],
        native={"flags": ["--worktree"], "slash_commands": ["/init"]},
    )
    assert census.schema_version == "agentify.census/1"
    assert len(census.skills) == 1
    assert census.skills[0].name == "test"
    assert census.native.flags == ["--worktree"]


def test_render_status_text():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "test", "source": "project", "path": "/tmp/test/SKILL.md"}],
    )
    text = render_status_text(census)
    assert "test" in text


def test_status_json_schema():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "test", "source": "project", "path": "/tmp/test/SKILL.md"}],
        coverage={"from": "2026-06-17", "to": "2026-07-14", "sessions": 2},
    )
    data = json.loads(status_json(census))
    assert data["schema_version"] == "agentify.census/1"
    assert len(data["skills"]) == 1


def test_enumeration_no_duplicates():
    skills = enumerate_project_skills(FIXTURES)
    names = [s["name"] for s in skills]
    assert len(names) == len(set(names))

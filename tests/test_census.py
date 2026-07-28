import json
import os
import tempfile
from datetime import datetime, timezone

from agentify.census.inventory import (
    compute_listing_budget_rank,
    enumerate_native_flags,
    enumerate_project_skills,
    parse_native_flags,
    read_settings_precedence,
)
from agentify.census.usage import merge_skill_usage
from agentify.census.classify import (
    classify_firing_mode,
    classify_invocations,
    classify_listing_status,
)
from agentify.census.report import build_census, render_status_text, render_list, status_json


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


def test_read_settings_precedence_managed_wins(tmp_path, monkeypatch):
    # ARCH decision 9: managed > local > project > user. The buggy
    # implementation applied `.update()` in the opposite order, so the
    # lowest-priority file (user) won every conflict.
    home = tmp_path / "home"
    (home / ".claude").mkdir(parents=True)
    (home / ".claude" / "settings.json").write_text(
        json.dumps({"winner": "user", "user_only": True})
    )
    monkeypatch.setenv("HOME", str(home))

    project_dir = tmp_path / "proj"
    (project_dir / ".claude").mkdir(parents=True)
    (project_dir / ".claude" / "settings.json").write_text(
        json.dumps({"winner": "project", "project_only": True})
    )
    (project_dir / ".claude" / "settings.local.json").write_text(
        json.dumps({"winner": "local", "local_only": True})
    )
    managed_path = tmp_path / "managed-settings.json"
    managed_path.write_text(json.dumps({"winner": "managed", "managed_only": True}))

    settings = read_settings_precedence(str(project_dir), managed_path=str(managed_path))
    assert settings["winner"] == "managed"
    # lower-priority keys not overridden still come through
    assert settings["user_only"] is True
    assert settings["project_only"] is True
    assert settings["local_only"] is True
    assert settings["managed_only"] is True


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


def test_compute_listing_budget_decay_and_demotion():
    now = datetime(2026, 7, 19, tzinfo=timezone.utc)
    skills = [
        {"name": "fresh", "source": "project", "description": "x" * 900},
        {"name": "stale", "source": "project", "description": "y" * 900},
        {"name": "builtin-thing", "source": "builtin", "description": "z" * 900},
    ]
    usage = {
        # used yesterday: decay ~1 -> score ~20
        "fresh": {"usageCount": 20, "lastUsedAt": "2026-07-18T00:00:00Z"},
        # used 70 days ago: decay floors at 0.1 -> score ~2
        "stale": {"usageCount": 20, "lastUsedAt": "2026-05-10T00:00:00Z"},
    }
    budget = compute_listing_budget_rank(skills, usage, budget_chars=1000, now=now)
    # only 1000 chars of budget for 1800 chars of non-builtin descriptions:
    # the higher-scoring "fresh" skill keeps its slot, "stale" is demoted.
    assert "stale" in budget["demoted"]
    assert "fresh" not in budget["demoted"]
    # builtins are exempt from the budget entirely
    assert "builtin-thing" not in budget["demoted"]
    # A2-3: the over-budget mode must be "priority" so trigger.diagnose_result's
    # mode=="priority" check can reach the "demoted by listing budget" diagnosis.
    assert budget["mode"] == "priority"


def test_compute_listing_budget_rank_fits_mode():
    skills = [{"name": "a", "source": "project", "description": "x" * 10}]
    usage = {"a": {"usageCount": 0}}
    budget = compute_listing_budget_rank(skills, usage, budget_chars=1000)
    assert budget["mode"] == "fits"
    assert budget["demoted"] == []


def test_classify_listing_status_wiring():
    assert classify_listing_status("b", {"usageCount": 0}, {}, is_builtin=True) == "full"
    # A2-2: usageCount==0 alone must NOT force name-only — a zero-usage
    # skill that isn't actually demoted (budget fits) is "full".
    assert classify_listing_status("never-used", {"usageCount": 0}, {}) == "full"
    assert (
        classify_listing_status(
            "demoted-skill",
            {"usageCount": 3},
            {"mode": "priority", "demoted": ["demoted-skill"]},
        )
        == "truncated"
    )
    assert (
        classify_listing_status("healthy", {"usageCount": 3}, {"mode": "fits", "demoted": []})
        == "full"
    )


def test_classify_listing_status_under_budget_all_full():
    # LISTING must not contradict the budget line: when everything fits,
    # a zero-usage skill still reads "full", not "name-only".
    skills = [
        {"name": "used", "source": "project", "description": "x" * 10},
        {"name": "unused", "source": "project", "description": "y" * 10},
    ]
    usage = {"used": {"usageCount": 5}, "unused": {"usageCount": 0}}
    budget = compute_listing_budget_rank(skills, usage, budget_chars=1000)
    assert budget["mode"] == "fits"
    for s in skills:
        assert classify_listing_status(s["name"], usage.get(s["name"], {}), budget) == "full"


def test_classify_listing_status_over_budget_demotes_zero_usage():
    skills = [
        {"name": "used", "source": "project", "description": "x" * 900},
        {"name": "unused", "source": "project", "description": "y" * 900},
    ]
    usage = {"used": {"usageCount": 5}, "unused": {"usageCount": 0}}
    budget = compute_listing_budget_rank(skills, usage, budget_chars=1000)
    assert budget["mode"] == "priority"
    assert "unused" in budget["demoted"]
    assert classify_listing_status("unused", usage["unused"], budget) != "full"
    assert classify_listing_status("used", usage["used"], budget) == "full"


NATIVE_HELP_FIXTURE = """
Usage: claude [options] [command] [prompt]

Options:
  -c, --continue                    Continue the most recent conversation
  -p, --print                       Print response and exit (useful for pipes)
  --print)                          malformed continuation line
  -v, --version                     Output the version number
  -h, --help                        Display help for command
  --dangerously-skip-permissions    Bypass all permission checks in Docker

Examples:
  - Chain commands with -c, --print) for scripting, or reference a
    project's /skill-name. skill directly in a prompt.
"""


def test_parse_native_flags_strips_garbage():
    flags = parse_native_flags(NATIVE_HELP_FIXTURE)
    assert "-c" in flags
    assert "--continue" in flags
    assert "-p" in flags
    assert "--print" in flags
    assert "-v" in flags
    assert "--version" in flags
    assert "--dangerously-skip-permissions" in flags
    # no trailing punctuation, no comma-glued fragments, no bogus slash commands
    assert "--print)" not in flags
    assert "-c," not in flags
    assert not any(f.startswith("/") for f in flags)
    assert len(flags) == len(set(flags))


def test_enumerate_native_flags_missing_binary_falls_back_gracefully(monkeypatch):
    monkeypatch.delenv("AGENTIFY_CLAUDE_BIN", raising=False)
    result = enumerate_native_flags(claude_bin="/no/such/claude-binary-xyz")
    assert result["flags"] == []
    assert result["slash_commands"] == ["/insights"]


def test_enumerate_native_flags_honors_env_override(monkeypatch):
    monkeypatch.setenv("AGENTIFY_CLAUDE_BIN", "/no/such/claude-binary-xyz")
    result = enumerate_native_flags()
    assert result["flags"] == []
    assert result["slash_commands"] == ["/insights"]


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


def test_render_status_text_retention_message_is_self_contained():
    # A2-5: the coverage line must not point at nonexistent docs; it must
    # state the cleanupPeriodDays default-30 windowing plainly.
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "test", "source": "project", "path": "/tmp/test/SKILL.md"}],
        coverage={"from": "2026-06-17", "to": "2026-07-14", "sessions": 2},
    )
    text = render_status_text(census)
    assert "see docs" not in text
    assert "cleanupPeriodDays" in text
    assert "30" in text


def test_status_json_schema():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "test", "source": "project", "path": "/tmp/test/SKILL.md"}],
        coverage={"from": "2026-06-17", "to": "2026-07-14", "sessions": 2},
    )
    data = json.loads(status_json(census))
    assert data["schema_version"] == "agentify.census/1"
    assert len(data["skills"]) == 1


def test_classify_firing_mode_immediate_fire_is_prompt():
    sessions = [
        {
            "session_id": "s1",
            "messages": [
                {"role": "user", "content": "please clean this up", "timestamp": "t0"},
                {"role": "assistant", "content": "", "timestamp": "t1"},
            ],
        }
    ]
    fire_events = [{"session_id": "s1", "timestamp": "t1"}]
    assert classify_firing_mode("check", fire_events, sessions) == "prompt"


def test_classify_firing_mode_late_fire_is_state():
    # regression guard for the `_compute_min_gap` tautology bug: the buggy
    # implementation collapsed the gap to ~1 for every fire event, so a
    # skill firing 20 turns after the user's prompt was misclassified as
    # "prompt" instead of "state".
    messages = [{"role": "user", "content": "please clean this up", "timestamp": "t0"}]
    for i in range(1, 21):
        messages.append(
            {"role": "assistant", "content": f"working step {i}", "timestamp": f"t{i}"}
        )
    sessions = [{"session_id": "s1", "messages": messages}]
    fire_events = [{"session_id": "s1", "timestamp": "t20"}]
    assert classify_firing_mode("check", fire_events, sessions) == "state"


def test_classify_firing_mode_late_fire_missing_timestamps_is_state():
    # A2-1 SAFETY regression: the buggy `_find_fire_index` resolved the
    # fire's position by timestamp *equality*. When every message shares
    # the same (missing) timestamp, that always matches the first message
    # in the session, collapsing the gap to ~0 and misclassifying a fire
    # 15 turns after the user prompt as "prompt". Ambiguous position must
    # fail safe to "state", never "prompt".
    messages = [{"role": "user", "content": "please clean this up", "timestamp": ""}]
    for i in range(1, 16):
        messages.append(
            {"role": "assistant", "content": f"working step {i}", "timestamp": ""}
        )
    sessions = [{"session_id": "s1", "messages": messages}]
    fire_events = [{"session_id": "s1", "timestamp": ""}]
    assert classify_firing_mode("check", fire_events, sessions) == "state"


def test_classify_firing_mode_late_fire_duplicate_timestamps_is_state():
    # A2-1 SAFETY regression: duplicate (non-empty) timestamps are just as
    # ambiguous as missing ones — matching the first occurrence can
    # silently resolve to the wrong, much-earlier message.
    messages = [{"role": "user", "content": "please clean this up", "timestamp": "dup"}]
    for i in range(1, 16):
        messages.append(
            {"role": "assistant", "content": f"working step {i}", "timestamp": "dup"}
        )
    sessions = [{"session_id": "s1", "messages": messages}]
    fire_events = [{"session_id": "s1", "timestamp": "dup"}]
    assert classify_firing_mode("check", fire_events, sessions) == "state"


def test_classify_firing_mode_uses_index_identity_over_timestamp():
    # With a real `index` on the fire record (as transcripts.py now
    # attaches), position is resolved by identity even when timestamps
    # collide — this is the "real" fix path; the ts-based fallback above
    # only covers callers that don't have an index.
    messages = [{"role": "user", "content": "please clean this up", "timestamp": "dup"}]
    for i in range(1, 16):
        messages.append(
            {"role": "assistant", "content": f"working step {i}", "timestamp": "dup"}
        )
    sessions = [{"session_id": "s1", "messages": messages}]
    fire_events = [{"session_id": "s1", "timestamp": "dup", "index": 15}]
    assert classify_firing_mode("check", fire_events, sessions) == "state"


def test_classify_invocations_split():
    sessions = [
        {
            "session_id": "s1",
            "messages": [
                {"role": "user", "content": "please run the check skill", "timestamp": "t0"},
                {"role": "assistant", "content": "", "timestamp": "t1"},
                {"role": "user", "content": "do it again", "timestamp": "t2"},
                {"role": "assistant", "content": "", "timestamp": "t3"},
                {"role": "user", "content": "clean up this file", "timestamp": "t4"},
                {"role": "assistant", "content": "", "timestamp": "t5"},
            ],
        }
    ]
    fire_events = [
        {"session_id": "s1", "timestamp": "t1"},  # named directly -> user
        {"session_id": "s1", "timestamp": "t3"},  # "do it" consent, climbs back -> user
        {"session_id": "s1", "timestamp": "t5"},  # unrelated prose -> model
        {"session_id": "missing-session", "timestamp": "t9"},  # unresolvable -> unclassifiable
    ]
    counts = classify_invocations("check", fire_events, sessions)
    assert counts == {"user": 2, "model": 1, "unclassifiable": 1}


def test_build_census_populates_invocation_split():
    sessions = [
        {
            "session_id": "s1",
            "messages": [
                {"role": "user", "content": "please run the check skill", "timestamp": "t0"},
                {"role": "assistant", "content": "", "timestamp": "t1"},
            ],
        }
    ]
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "check", "source": "project", "path": "/tmp/x/SKILL.md"}],
        transcript_attributions={"check": [{"session_id": "s1", "timestamp": "t1"}]},
        sessions=sessions,
    )
    skill = next(s for s in census.skills if s.name == "check")
    assert skill.invocation == {"user": 1, "model": 0, "unclassifiable": 0}


def test_classify_firing_mode_ignores_unrelated_earlier_turns():
    # regression guard for `_has_unnamed_fires` scanning the whole session:
    # an early, unrelated message must not make the skill look "unnamed"
    # when the turn immediately preceding the fire explicitly names it.
    sessions = [
        {
            "session_id": "s1",
            "messages": [
                {"role": "user", "content": "hi there, how are you", "timestamp": "t0"},
                {"role": "assistant", "content": "doing fine", "timestamp": "t0b"},
                {
                    "role": "user",
                    "content": "please run the check skill now",
                    "timestamp": "t1",
                },
                {"role": "assistant", "content": "", "timestamp": "t2"},
            ],
        }
    ]
    fire_events = [{"session_id": "s1", "timestamp": "t2"}]
    assert classify_firing_mode("check", fire_events, sessions) == "user-only"


def test_fired_but_absent_skill_surfaced():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "test", "source": "project", "path": "/tmp/test/SKILL.md"}],
        transcript_attributions={
            "test": [{"session_id": "s1", "timestamp": "t1"}],
            "kpi-report": [
                {"session_id": "s1", "timestamp": "t1"},
                {"session_id": "s1", "timestamp": "t2"},
            ],
        },
    )
    names = {s.name: s for s in census.skills}
    assert "kpi-report" in names
    ghost = names["kpi-report"]
    assert ghost.source == "fired-but-absent"
    assert ghost.path is None
    assert ghost.fires == 2
    assert ghost.listing == "hidden"
    assert any("kpi-report" in w for w in census.warnings)
    assert any("builtin" in w for w in census.warnings)


def test_build_census_accepts_boolean_skill_override():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "gizmo", "source": "project", "path": "/tmp/a/SKILL.md"}],
        skill_overrides={"gizmo": False},
    )
    gizmo = next(s for s in census.skills if s.name == "gizmo")
    assert gizmo.override is False


def test_render_status_text_team_view_renders_boolean_override():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "gizmo", "source": "project", "path": "/tmp/a/SKILL.md"}],
        skill_overrides={"gizmo": False},
    )
    team_text = render_status_text(census, team=True)
    assert "TEAM POLICY" in team_text
    assert "gizmo" in team_text.split("TEAM POLICY")[1]


def test_status_json_with_boolean_override_serializes():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "gizmo", "source": "project", "path": "/tmp/a/SKILL.md"}],
        skill_overrides={"gizmo": False},
    )
    data = json.loads(status_json(census))
    gizmo = next(s for s in data["skills"] if s["name"] == "gizmo")
    assert gizmo["override"] is False


def test_render_status_text_sections_and_team():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "proj-skill", "source": "project", "path": "/tmp/a/SKILL.md"}],
        user_skills=[{"name": "user-skill", "source": "user", "path": "/tmp/b/SKILL.md"}],
        skill_overrides={"proj-skill": "user-invocable-only"},
    )
    text = render_status_text(census)
    assert "THIS PROJECT" in text
    assert "YOUR MACHINE" in text
    assert "FIXABLE BY" in text
    assert "proj-skill" in text
    assert "user-skill" in text
    # project skills must appear in THIS PROJECT, not YOUR MACHINE
    this_project_section = text.split("YOUR MACHINE")[0]
    assert "proj-skill" in this_project_section
    assert "user-skill" not in this_project_section

    team_text = render_status_text(census, team=True)
    assert "TEAM POLICY" in team_text
    assert "proj-skill: user-invocable-only" in team_text
    assert "TEAM POLICY" not in text


def test_render_list():
    census = build_census(
        project_dir="/tmp",
        project_skills=[{"name": "proj-skill", "source": "project", "path": "/tmp/a/SKILL.md"}],
    )
    text = render_list(census)
    assert "SKILLS" in text
    assert "proj-skill" in text
    assert "/proj-skill" in text
    assert "COMMANDS" in text


def test_enumeration_no_duplicates():
    skills = enumerate_project_skills(FIXTURES)
    names = [s["name"] for s in skills]
    assert len(names) == len(set(names))


def test_census_new_components():
    lsps = [{"plugin": "my-plugin", "config": {"server": "lsp-server"}, "type": "lsp"}]
    monitors = [{"plugin": "my-plugin", "config": {"cmd": "tail -f"}, "type": "monitor"}]
    themes = [{"plugin": "my-plugin", "files": ["dark.json"], "type": "theme"}]
    user_configs = [{"plugin": "my-plugin", "config": {"API_KEY": "string"}, "type": "user_config"}]

    census = build_census(
        project_dir="/tmp",
        plugin_lsps=lsps,
        plugin_monitors=monitors,
        plugin_themes=themes,
        plugin_user_configs=user_configs,
    )

    assert census.lsps == lsps
    assert census.monitors == monitors
    assert census.themes == themes
    assert census.user_configs == user_configs

    # Assert rendering output has LSP, Monitor, Theme, and userConfig section
    text = render_status_text(census)
    assert "LSP SERVERS" in text
    assert "BACKGROUND MONITORS" in text
    assert "THEMES" in text
    assert "USER CONFIGURATION SCHEMAS" in text
    assert "my-plugin" in text

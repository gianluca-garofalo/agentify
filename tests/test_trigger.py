import os

from agentify.memory.store import write_vocabulary_entry
from agentify.trigger import (
    schedule_probes,
    classify_skill_from_history,
    diagnose_result,
    run_trigger_test,
)

FAKE_CLAUDE = os.path.join(os.path.dirname(__file__), "fake_claude.py")


def test_schedule_probes_empty():
    result = schedule_probes([], {}, {})
    assert result["total_probes"] == 0


def test_schedule_probes_never_fired():
    skills = [{"name": "test-skill", "source": "project"}]
    result = schedule_probes(skills, {}, {})
    assert result["total_probes"] >= 1


def test_schedule_probes_dry_run():
    skills = [{"name": "test-skill", "source": "project"}]
    result = schedule_probes(skills, {}, {}, dry_run=True)
    assert "probes" in result
    assert result["passive_answered"] == 0


def test_schedule_probes_passive():
    skills = [{"name": "commit", "source": "project"}]
    result = schedule_probes(skills, {"commit": [{"session_id": "s1"}]}, {"commit": {"usageCount": 5}})
    assert result["passive_answered"] == 1


def test_classify_never_fired():
    assert classify_skill_from_history("test", [], []) == "never"


def test_classify_from_description():
    assert classify_skill_from_history("check", [], [], "run after making changes") == "state"


def test_diagnose_broken():
    d = diagnose_result("test", 0, 3, 0, 3, {"mode": "fits"})
    assert d["diagnosis"] == "broken description"


def test_diagnose_outcompeted():
    d = diagnose_result("test", 3, 3, 0, 3, {"mode": "fits"})
    assert d["diagnosis"] == "out-competed"


def test_diagnose_demoted():
    d = diagnose_result("test", 3, 3, 0, 3, {"mode": "priority"})
    assert d["diagnosis"] == "demoted by listing budget"


def test_diagnose_working():
    d = diagnose_result("test", 3, 3, 3, 3, {"mode": "fits"})
    assert d["diagnosis"] == "working"


def test_schedule_probes_skips_state_triggered():
    skills = [
        {"name": "state-skill", "firing_mode": "state"},
        {"name": "prompt-skill", "firing_mode": "prompt"},
    ]
    result = schedule_probes(skills, {}, {})
    assert result["total_probes"] >= 1
    # Check that state-skill is not scheduled
    assert all(p["skill"] != "state-skill" for p in result["probes"])
    assert any("state-triggered" in w for w in result["warnings"])


# --- run_trigger_test: the real engine ---


def test_dry_run_never_invokes_claude(monkeypatch, tmp_path):
    mark = tmp_path / "mark.txt"
    monkeypatch.setenv("FAKE_CLAUDE_MARK_FILE", str(mark))
    result = run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=True,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
    )
    assert result["dry_run"] is True
    assert result["would_probe"] == ["commit"]
    assert not mark.exists()


def test_dry_run_reports_passive_vs_probe():
    result = run_trigger_test(
        skills=[
            {"name": "commit", "firing_mode": "prompt", "description": "d"},
            {"name": "never-tested", "firing_mode": "prompt", "description": "d"},
        ],
        attributions={"commit": [{"session_id": "s1"}]},
        usage={},
        sessions=[],
        dry_run=True,
        claude_bin=FAKE_CLAUDE,
    )
    assert result["passive_answered"] == ["commit"]
    assert result["would_probe"] == ["never-tested"]


def test_dry_run_reports_state_skipped():
    result = run_trigger_test(
        skills=[{"name": "check", "firing_mode": "state", "description": "d"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=True,
        claude_bin=FAKE_CLAUDE,
    )
    assert result["state_skipped"] == ["check"]
    assert result["would_probe"] == []
    assert any("state-triggered" in w for w in result["warnings"])


def test_control_arm_asserted_clean(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    result = run_trigger_test(
        skills=[],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
    )
    assert result["control_clean"] is True
    assert not any("leaking" in w for w in result["warnings"])


def test_control_arm_flags_a_leaking_sandbox(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    result = run_trigger_test(
        skills=[],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
    )
    assert result["control_clean"] is False
    assert any("leaking" in w for w in result["warnings"])


def test_live_cohort_fire_and_memory_write(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    result = run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["cohort_fires"]["commit"] == 1
    assert result["collision_matrix"]["commit"] == ["commit"]
    assert result["diagnoses"]["commit"]["diagnosis"] == "working"

    entry_path = tmp_path / ".agentify" / "memory" / "tests" / "commit.md"
    assert entry_path.exists()


def test_live_zero_in_cohort_runs_solo_and_diagnoses_broken(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    result = run_trigger_test(
        skills=[{"name": "ghost", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["cohort_fires"]["ghost"] == 0
    assert result["solo_fires"]["ghost"] == 0
    assert result["diagnoses"]["ghost"]["diagnosis"] == "broken description"


def test_live_max_runs_caps_and_reports_dropped(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    skills = [
        {"name": f"skill-{i}", "firing_mode": "prompt", "description": "d", "body": "b"}
        for i in range(5)
    ]
    result = run_trigger_test(
        skills=skills,
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
        max_runs=2,
    )
    assert result["n"] == 2
    assert len(result["dropped"]) == 3


def test_live_budget_minutes_caps_and_reports_dropped(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    skills = [
        {"name": f"skill-{i}", "firing_mode": "prompt", "description": "d", "body": "b"}
        for i in range(3)
    ]
    result = run_trigger_test(
        skills=skills,
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
        budget_minutes=0,
    )
    assert result["n"] == 0
    assert len(result["dropped"]) == 3


def test_live_passive_answered_never_probed(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_MARK_FILE", str(tmp_path / "mark.txt"))
    result = run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d"}],
        attributions={"commit": [{"session_id": "s1"}]},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["passive_answered"] == ["commit"]
    assert "commit" not in result["collision_matrix"]


def test_live_state_triggered_never_probed(monkeypatch, tmp_path):
    result = run_trigger_test(
        skills=[{"name": "check", "firing_mode": "state", "description": "d"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["state_skipped"] == ["check"]
    assert "check" not in result["collision_matrix"]
    assert any("state-triggered" in w for w in result["warnings"])


def test_live_probe_uses_mined_vocabulary_and_reports_tier(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    write_vocabulary_entry(
        str(tmp_path),
        "opener-1",
        "can you save my work please",
        sources=[{"session": "s1", "message": 0}],
        extra={"skill": "commit"},
    )
    result = run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["probe_tiers"]["commit"] == 1

    entry_path = tmp_path / ".agentify" / "memory" / "tests" / "commit.md"
    content = entry_path.read_text()
    assert "tier: 1" in content


def test_live_probe_falls_back_to_body_tier_without_vocabulary(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    result = run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["probe_tiers"]["commit"] == 3


def test_live_probe_pool_scoped_to_provided_skills_only(monkeypatch, tmp_path):
    monkeypatch.delenv("FAKE_CLAUDE_FIRE", raising=False)
    result = run_trigger_test(
        skills=[{"name": "only-this-one", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert list(result["collision_matrix"].keys()) == ["only-this-one"]
    assert list(result["cohort_fires"].keys()) == ["only-this-one"]


def test_live_demoted_diagnosis_reachable_end_to_end(monkeypatch, tmp_path):
    def fake_run_probe(prompt, *, claude_bin=None, skill_usage=None, project_skills=None, **_):
        names = [s["name"] for s in (project_skills or [])]
        fired = ["ghost"] if len(names) == 1 else []
        return {
            "fired": bool(fired),
            "skill": fired[0] if fired else None,
            "skills": fired,
            "wall_clock_s": 0.0,
            "all_tools": [],
        }

    monkeypatch.setattr("agentify.trigger.run_probe", fake_run_probe)
    skills = [
        {"name": "big1", "firing_mode": "prompt", "description": "x" * 1536, "body": "b"},
        {"name": "ghost", "firing_mode": "prompt", "description": "d", "body": "b"},
    ]
    usage = {"big1": {"usageCount": 10, "lastUsedAt": "2026-07-19T00:00:00Z"}}
    result = run_trigger_test(
        skills=skills,
        attributions={},
        usage=usage,
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )
    assert result["budget_info"]["mode"] == "priority"
    assert result["diagnoses"]["ghost"]["diagnosis"] == "demoted by listing budget"


def test_live_probe_cache_reused(monkeypatch, tmp_path):
    monkeypatch.setenv("FAKE_CLAUDE_FIRE", "commit")
    cache_dir = str(tmp_path / "cache")

    monkeypatch.setenv("FAKE_CLAUDE_MARK_FILE", str(tmp_path / "mark1.txt"))
    run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path / "run1"),
        cache_dir=cache_dir,
    )
    # control + one cohort probe (no cache yet)
    first_invocations = (tmp_path / "mark1.txt").read_text().count("invoked")
    assert first_invocations == 2

    monkeypatch.setenv("FAKE_CLAUDE_MARK_FILE", str(tmp_path / "mark2.txt"))
    run_trigger_test(
        skills=[{"name": "commit", "firing_mode": "prompt", "description": "d", "body": "b"}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        claude_bin=FAKE_CLAUDE,
        project_dir=str(tmp_path / "run2"),
        cache_dir=cache_dir,
    )
    # control still runs fresh every time, but the cohort probe is a cache
    # hit now -- so only the control probe invokes the binary.
    second_invocations = (tmp_path / "mark2.txt").read_text().count("invoked")
    assert second_invocations == 1


def test_run_trigger_test_with_subagent(monkeypatch, tmp_path):
    def mock_run_probe(prompt, *, is_subagent=False, disallowed_tools=None, max_turns=None, **kwargs):
        return {
            "fired": True,
            "skills": ["my-agent"],
            "subagent_diagnostics": {
                "spawned": True,
                "terminated_on_time": True,
                "stayed_within_constraints": True,
                "disallowed_tools_called": []
            }
        }
    monkeypatch.setattr("agentify.trigger.run_probe", mock_run_probe)

    # Let's create an agent markdown file with frontmatter (maxTurns and disallowedTools)
    agent_path = tmp_path / "AGENT.md"
    agent_path.write_text("---\nname: my-agent\ndisallowedTools:\n  - bash\nmaxTurns: 5\n---\n")

    result = run_trigger_test(
        skills=[{"name": "my-agent", "type": "agent", "path": str(agent_path)}],
        attributions={},
        usage={},
        sessions=[],
        dry_run=False,
        project_dir=str(tmp_path),
        cache_dir=str(tmp_path / "cache"),
    )

    assert "my-agent" in result["subagent_diagnostics"]
    diagnostics = result["subagent_diagnostics"]["my-agent"]
    assert diagnostics["spawned"] is True
    assert diagnostics["terminated_on_time"] is True
    assert diagnostics["stayed_within_constraints"] is True

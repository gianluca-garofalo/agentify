from agentify.trigger import (
    schedule_probes,
    classify_skill_from_history,
    diagnose_result,
)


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

from agentify.loop import (
    split_evidence,
    generate_artifact,
    _test_generated_skill,
    run_closed_loop,
)


def test_split_evidence():
    msgs = ["a", "b", "c", "d"]
    fit, test = split_evidence(msgs, held_out_ratio=0.5)
    assert len(fit) > 0
    assert len(test) > 0
    assert len(fit) + len(test) == len(msgs)


def test_split_evidence_small():
    msgs = ["only"]
    fit, test = split_evidence(msgs)
    assert len(fit) == 1
    assert len(test) == 0


def test_split_no_overlap():
    msgs = ["a", "b", "c", "d"]
    fit, test = split_evidence(msgs, held_out_ratio=0.5)
    for m in fit:
        assert m not in test


def test_generate_artifact():
    artifact = generate_artifact(
        ["help with X", "need X"], "test-skill", "A test", "Do thing"
    )
    assert artifact["name"] == "test-skill"
    assert artifact["generated_from"] == 2


def test_test_generated_skill():
    artifact = generate_artifact(["help"], "test", "desc", "instr")
    result = _test_generated_skill(artifact, ["prompt"], [], {}, {"mode": "fits"})
    assert result["solo"]["fired"] is True


def test_test_generated_skill_demoted():
    artifact = generate_artifact([], "test", "desc", "instr")
    result = _test_generated_skill(artifact, [], [], {}, {"mode": "priority"})
    assert result["demoted"] is True


def test_run_closed_loop(tmp_path):
    result = run_closed_loop(
        "test", ["msg1", "msg2", "msg3"], str(tmp_path), str(tmp_path)
    )
    assert "solo" in result
    assert "cohort" in result
    assert "pass" in result

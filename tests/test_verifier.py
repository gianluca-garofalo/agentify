from agentify.verifier import Verifier


def test_passing_check():
    v = Verifier(checks=[("true",)])
    r = v.verify()
    assert r.passed is True
    assert r.configured is True


def test_failing_check():
    v = Verifier(checks=[("python3 -c 'exit(1)'",)])
    r = v.verify()
    assert r.passed is False
    assert r.configured is True


def test_missing_command():
    v = Verifier(checks=[("nonexistent-cmd-xyz",)])
    r = v.verify()
    assert r.passed is False
    assert r.configured is True


def test_empty_checks():
    v = Verifier(checks=[])
    r = v.verify()
    assert r.passed is False
    assert r.configured is False


def test_default_checks():
    v = Verifier()
    r = v.verify()
    assert r.passed is False
    assert r.configured is False


def test_multiple_checks():
    v = Verifier(checks=[("true",), ("python3 -c 'exit(0)'",)])
    r = v.verify()
    assert r.passed is True
    assert r.configured is True


def test_string_check():
    v = Verifier(checks=["true"])
    r = v.verify()
    assert r.passed is True
    assert r.configured is True

from agentify.models import SkillInfo, VerificationResult


class TestVerificationResult:
    def test_passed(self):
        assert VerificationResult(passed=True).passed is True

    def test_failed(self):
        r = VerificationResult(passed=False, failures=["lint error"])
        assert len(r.failures) == 1

    def test_configured_default(self):
        r = VerificationResult(passed=False)
        assert r.configured is True


class TestSkillInfoOverride:
    def test_accepts_string_override(self):
        assert SkillInfo(name="s", source="project", override="off").override == "off"

    def test_accepts_boolean_false_override(self):
        assert SkillInfo(name="s", source="project", override=False).override is False

    def test_accepts_boolean_true_override(self):
        assert SkillInfo(name="s", source="project", override=True).override is True

    def test_accepts_none_override(self):
        assert SkillInfo(name="s", source="project").override is None

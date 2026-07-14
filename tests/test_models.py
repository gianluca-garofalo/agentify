from agentify.models import VerificationResult


class TestVerificationResult:
    def test_passed(self):
        assert VerificationResult(passed=True).passed is True

    def test_failed(self):
        r = VerificationResult(passed=False, failures=["lint error"])
        assert len(r.failures) == 1

    def test_configured_default(self):
        r = VerificationResult(passed=False)
        assert r.configured is True

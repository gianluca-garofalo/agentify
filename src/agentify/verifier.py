import subprocess
from dataclasses import dataclass

from agentify.models import VerificationResult


@dataclass
class _Check:
    command: str
    description: str = ""


class Verifier:
    def __init__(
        self, checks: list[str | tuple[str, ...]] | None = None, timeout_seconds: int = 60
    ):
        self._checks = []
        if checks is None:
            self._configured = False
        else:
            self._configured = True
            for entry in checks:
                if isinstance(entry, str):
                    self._checks.append(_Check(command=entry, description=entry))
                elif len(entry) == 1:
                    self._checks.append(_Check(command=entry[0], description=entry[0]))
                else:
                    self._checks.append(
                        _Check(command=entry[0], description=entry[1] or entry[0])
                    )
        self._timeout = timeout_seconds

    def verify(self) -> VerificationResult:
        if not self._configured or not self._checks:
            return VerificationResult(passed=False, configured=False)
        failures = []
        for c in self._checks:
            try:
                r = subprocess.run(
                    c.command,
                    shell=True,
                    capture_output=True,
                    text=True,
                    timeout=self._timeout,
                )
                if r.returncode != 0:
                    output = r.stderr.strip() or r.stdout.strip() or "non-zero"
                    failures.append(f"[{c.description}] {output}")
            except subprocess.TimeoutExpired:
                failures.append(f"[{c.description}] timed out")
        return VerificationResult(passed=len(failures) == 0, failures=failures)

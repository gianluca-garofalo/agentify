from pydantic import BaseModel


class VerificationResult(BaseModel):
    passed: bool
    configured: bool = True
    failures: list[str] = []

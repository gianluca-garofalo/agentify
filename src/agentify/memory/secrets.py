import math
import re


_REDACTION_STRING = "[REDACTED]"

_HIGH_ENTROPY_THRESHOLD = 4.5


def _entropy(s: str) -> float:
    if not s:
        return 0.0
    s_len = len(s)
    counts = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    return -sum((c / s_len) * math.log2(c / s_len) for c in counts.values())


_API_KEY_PATTERN = re.compile(
    r"(?i)(?:api[_-]?key|apikey|secret|token|password|credential)"
    r"[=:]\s*['\"]?([A-Za-z0-9_\-\.]{16,})['\"]?"
)


_TOKEN_PATTERNS = [
    (re.compile(r"(?i)sk-[A-Za-z0-9_-]{20,}"), "sk_api_key"),
    (re.compile(r"(?i)ghp_[A-Za-z0-9_-]{36,}"), "ghp_token"),
    (re.compile(r"(?i)gho_[A-Za-z0-9_-]{36,}"), "gho_token"),
    (re.compile(r"(?i)ghu_[A-Za-z0-9_-]{36,}"), "ghu_token"),
    (re.compile(r"(?i)xox[baprs]-[A-Za-z0-9_-]{10,}"), "slack_token"),
]


def _scan_line_entropy(line: str) -> list[dict]:
    findings = []
    for token in line.split():
        cleaned = token.strip("'\",.;:!?()[]{}")
        if len(cleaned) >= 20 and _entropy(cleaned) > _HIGH_ENTROPY_THRESHOLD:
            findings.append({
                "type": "high_entropy",
                "content": cleaned[:40],
            })
    return findings


def scan_text(text: str) -> list[dict]:
    findings = []

    for match in _API_KEY_PATTERN.finditer(text):
        value = match.group(1)
        findings.append({
            "type": "api_key_pattern",
            "content": value[:40],
            "start": match.start(1),
            "end": match.end(1),
        })

    for pattern, label in _TOKEN_PATTERNS:
        for match in pattern.finditer(text):
            findings.append({
                "type": label,
                "content": match.group(0)[:40],
                "start": match.start(0),
                "end": match.end(0),
            })

    for i, line in enumerate(text.splitlines()):
        findings.extend(_scan_line_entropy(line))

    return findings


def redact_text(text: str) -> str:
    findings = scan_text(text)
    if not findings:
        return text
    result = text
    for f in sorted(findings, key=lambda x: x.get("start", 0), reverse=True):
        start = f.get("start", -1)
        end = f.get("end", -1)
        if start >= 0 and end > start:
            result = result[:start] + _REDACTION_STRING + result[end:]
    return result


def is_safe_to_write(text: str) -> bool:
    return len(scan_text(text)) == 0

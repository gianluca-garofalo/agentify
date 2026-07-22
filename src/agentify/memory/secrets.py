import re

from detect_secrets.core import scan as detect_scan
from detect_secrets.settings import default_settings


_REDACTION_STRING = "[REDACTED]"

_SPAN_CHARSET = re.compile(r"[A-Za-z0-9_\-+/]")


def _entropy_ok(plugin, value: str) -> bool:
    limit = getattr(plugin, "entropy_limit", None)
    if limit is None:
        return True
    try:
        return plugin.calculate_shannon_entropy(value) > limit
    except (ValueError, ZeroDivisionError):
        return False


def _expand_span(line: str, start: int, end: int) -> tuple[int, int]:
    while start > 0 and _SPAN_CHARSET.match(line[start - 1]):
        start -= 1
    while end < len(line) and _SPAN_CHARSET.match(line[end]):
        end += 1
    return start, end


def _scan_line(plugins_by_type: dict, line: str) -> list[dict]:
    findings = []
    for secret in detect_scan.scan_line(line):
        value = secret.secret_value
        if not value:
            continue
        plugin = plugins_by_type.get(secret.type)
        if plugin is not None and not _entropy_ok(plugin, value):
            continue
        for match in re.finditer(re.escape(value), line):
            start, end = _expand_span(line, match.start(), match.end())
            findings.append(
                {
                    "type": secret.type,
                    "content": line[start:end][:60],
                    "start": start,
                    "end": end,
                }
            )
    return findings


def _merge_spans(findings: list[dict]) -> list[dict]:
    if not findings:
        return findings
    ordered = sorted(findings, key=lambda f: f["start"])
    merged = [dict(ordered[0])]
    for f in ordered[1:]:
        last = merged[-1]
        if f["start"] <= last["end"]:
            last["end"] = max(last["end"], f["end"])
        else:
            merged.append(dict(f))
    return merged


def scan_text(text: str) -> list[dict]:
    findings = []
    offset = 0
    with default_settings():
        plugins_by_type = {p.secret_type: p for p in detect_scan.get_plugins()}
        for line in text.splitlines(keepends=True):
            stripped = line.rstrip("\r\n")
            for f in _scan_line(plugins_by_type, stripped):
                f["start"] += offset
                f["end"] += offset
                findings.append(f)
            offset += len(line)
    return _merge_spans(findings)


def redact_text(text: str) -> str:
    findings = scan_text(text)
    if not findings:
        return text
    result = text
    for f in sorted(findings, key=lambda x: x["start"], reverse=True):
        result = result[: f["start"]] + _REDACTION_STRING + result[f["end"] :]
    return result


def is_safe_to_write(text: str) -> bool:
    return len(scan_text(text)) == 0

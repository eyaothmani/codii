"""Détection de secrets codés en dur (clés API, tokens, mots de passe, clés privées)."""
from __future__ import annotations

import math
import re
from collections import Counter

from code_assistant.loader import SourceFile
from code_assistant.scanners.models import SUPPRESS_MARKER, Finding

SECRET_RULES: tuple[tuple[str, str, re.Pattern[str]], ...] = (
    ("private-key", "critical", re.compile(r"-----BEGIN (?:RSA |EC |DSA |OPENSSH |PGP )?PRIVATE KEY-----")),
    ("aws-access-key", "high", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github-token", "high", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}\b")),
    ("anthropic-api-key", "high", re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}")),
    ("openai-api-key", "high", re.compile(r"\bsk-(?!ant-)(?:proj-)?[A-Za-z0-9_\-]{32,}")),
    ("slack-token", "high", re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}")),
    ("google-api-key", "high", re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b")),
    ("stripe-live-key", "high", re.compile(r"\b(?:sk|rk)_live_[0-9a-zA-Z]{24,}\b")),
    ("jwt", "medium", re.compile(r"(?<![\w-])eyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}")),
    ("credentials-in-url", "high",
     re.compile(r"(?<![a-z0-9+.-])[a-z][a-z0-9+.-]{0,30}://[^\s:/@'\"]{1,256}:(?P<value>[^\s@'\"/]{3,256})@[^\s'\"]+", re.I)),
)

_KEYWORDS = r"(?:password|passwd|pwd|secret|api[_-]?key|access[_-]?token|auth[_-]?token|private[_-]?key|client[_-]?secret)"
# Répétitions bornées : sans borne, une longue ligne hostile coûte un temps quadratique (ReDoS).
_NAME = rf"(?P<name>[\w.-]{{0,80}}?{_KEYWORDS}[\w.-]{{0,80}})"
QUOTED_ASSIGNMENT = re.compile(
    rf"""(?i)(?<![\w.-]){_NAME}["']?\s{{0,20}}[:=]\s{{0,20}}["'](?P<value>[^"'\s]{{8,}})["']"""
)
# Fichiers .env / ini / yaml : valeurs souvent non quotées.
UNQUOTED_ASSIGNMENT = re.compile(
    rf"""(?i)^\s*(?:export\s+)?{_NAME}\s{{0,20}}[:=]\s{{0,20}}(?P<value>[^\s#"']{{8,}})\s*$"""
)

PEM_BEGIN = SECRET_RULES[0][2]
PEM_END = re.compile(r"-----END [A-Z ]*PRIVATE KEY-----")

PLACEHOLDER_HINTS = (
    "changeme", "change_me", "example", "xxxx", "your_", "your-", "<", ">", "${", "{{",
    "dummy", "placeholder", "redacted", "****", "getenv", "environ", "process.env",
    "secrets.", "vault", "todo",
)
PLACEHOLDER_VALUES = {"password", "secret", "pass", "pwd", "none", "null"}
MIN_GENERIC_ENTROPY = 3.0


def shannon_entropy(value: str) -> float:
    counts = Counter(value)
    total = len(value)
    return -sum(c / total * math.log2(c / total) for c in counts.values())


def _is_placeholder(value: str) -> bool:
    lowered = value.lower()
    return lowered in PLACEHOLDER_VALUES or any(hint in lowered for hint in PLACEHOLDER_HINTS)


def mask(value: str) -> str:
    return f"{value[:4]}…({len(value)} car.)" if len(value) > 4 else "****"


def redact_line(line: str, is_config: bool = True) -> str:
    """Masque tous les secrets probables d'une ligne. `is_config` : accepte aussi les valeurs non quotées."""
    if any(pattern.search(line) for _, _, pattern in SECRET_RULES):
        return "[ligne masquée : secret potentiel]"
    for pattern in (QUOTED_ASSIGNMENT, UNQUOTED_ASSIGNMENT) if is_config else (QUOTED_ASSIGNMENT,):
        for match in reversed(list(pattern.finditer(line))):
            if not _is_placeholder(match.group("value")):
                start, end = match.span("value")
                line = f"{line[:start]}[secret masqué]{line[end:]}"
    return line


def redact_text(text: str, is_config: bool) -> str:
    """Masque les secrets d'un fichier (clés PEM multi-lignes comprises) sans changer le nombre de lignes."""
    out: list[str] = []
    in_pem = False
    for line in text.split("\n"):
        if in_pem or PEM_BEGIN.search(line):
            out.append("[clé privée masquée]")
            in_pem = not PEM_END.search(line)
        else:
            out.append(redact_line(line, is_config))
    return "\n".join(out)


def scan_secrets(source: SourceFile) -> list[Finding]:
    findings: list[Finding] = []
    is_config = source.language is None

    for line_no, line in enumerate(source.content.splitlines(), start=1):
        if SUPPRESS_MARKER in line:
            continue

        matched = False
        for rule_id, severity, pattern in SECRET_RULES:
            match = pattern.search(line)
            if not match:
                continue
            value = match.groupdict().get("value") or match.group(0)
            if rule_id == "credentials-in-url" and _is_placeholder(value):
                continue
            findings.append(Finding(
                rule_id, "secret", severity, source.rel_path, line_no,
                f"Secret potentiel ({rule_id}) : {mask(value)}",
                line.strip().replace(value, mask(value))[:200],
            ))
            matched = True
            break
        if matched:
            continue

        generic = QUOTED_ASSIGNMENT.search(line) or (is_config and UNQUOTED_ASSIGNMENT.search(line))
        if not generic:
            continue
        value = generic.group("value")
        if _is_placeholder(value) or shannon_entropy(value) < MIN_GENERIC_ENTROPY:
            continue
        findings.append(Finding(
            "hardcoded-credential", "secret", "high", source.rel_path, line_no,
            f"Identifiant codé en dur dans « {generic.group('name')} » : {mask(value)}",
            line.strip().replace(value, mask(value))[:200],
        ))
    return findings

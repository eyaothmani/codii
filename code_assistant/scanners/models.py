from __future__ import annotations

from dataclasses import asdict, dataclass

SEVERITY_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3}
CATEGORIES = {"secret", "security", "resource_leak", "memory_leak", "bug"}
SUPPRESS_MARKER = "nosec"


@dataclass(frozen=True)
class Finding:
    rule_id: str
    category: str
    severity: str
    file: str
    line: int
    message: str
    snippet: str

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def sort_key(self) -> tuple:
        return SEVERITY_ORDER.get(self.severity, 99), self.file, self.line


def severity_at_least(severity: str, threshold: str) -> bool:
    return SEVERITY_ORDER.get(severity, 99) <= SEVERITY_ORDER[threshold]

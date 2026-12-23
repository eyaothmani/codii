"""Règles regex multi-langages (JS/TS, PHP, Java…)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from code_assistant.loader import SourceFile
from code_assistant.scanners.models import SUPPRESS_MARKER, Finding

JS = {"js", "ts"}


@dataclass(frozen=True)
class LineRule:
    rule_id: str
    languages: frozenset[str]
    pattern: re.Pattern[str]
    category: str
    severity: str
    message: str


@dataclass(frozen=True)
class BalanceRule:
    """Fuite probable si les appels d'acquisition dépassent les appels de libération dans le fichier."""
    rule_id: str
    languages: frozenset[str]
    acquire: re.Pattern[str]
    release: re.Pattern[str]
    message: str


LINE_RULES: tuple[LineRule, ...] = (
    LineRule("eval-exec", frozenset(JS), re.compile(r"\beval\s*\(|\bnew\s+Function\s*\("),
             "security", "high", "Exécution de code dynamique (`eval` / `new Function`)."),
    LineRule("xss-sink", frozenset(JS), re.compile(r"\.(?:innerHTML|outerHTML)\s*=|dangerouslySetInnerHTML|document\.write\s*\("),
             "security", "medium", "Injection HTML non échappée : risque XSS."),
    LineRule("shell-injection", frozenset(JS), re.compile(r"\b(?:child_process\.)?exec(?:Sync)?\s*\(\s*[`'\"].{0,500}\$\{"),
             "security", "high", "Commande shell construite avec interpolation."),
    LineRule("token-in-localstorage", frozenset(JS), re.compile(r"localStorage\.setItem\(\s*['\"][^'\"]*(?:token|jwt|secret)", re.I),
             "secret", "medium", "Token stocké dans localStorage (lisible par tout script XSS)."),
    LineRule("eval-exec", frozenset({"php"}), re.compile(r"\b(?:eval|system|shell_exec|passthru|exec)\s*\("),
             "security", "high", "Exécution de code/commande dynamique."),
    LineRule("sql-injection", frozenset({"php"}), re.compile(r"\b(?:mysqli_query|->query)\s*\(.{0,500}\$_(?:GET|POST|REQUEST)"),
             "security", "high", "Entrée utilisateur directement dans une requête SQL."),
    LineRule("sql-injection", frozenset({"java", "kotlin", "csharp", "js", "ts", "go"}),
             re.compile(r"(?i)\"\s*(?:SELECT|INSERT|UPDATE|DELETE)\b[^\"]*\"\s*\+"),
             "security", "high", "Requête SQL construite par concaténation."),
    LineRule("shell-injection", frozenset({"java", "kotlin"}), re.compile(r"Runtime\.getRuntime\(\)\.exec\s*\("),
             "security", "medium", "Exécution de commande système."),
    LineRule("unclosed-resource", frozenset({"java"}),
             re.compile(r"^(?!\s*try\s*\().*\bnew\s+(?:FileInputStream|FileOutputStream|FileReader|FileWriter|BufferedReader|Socket|RandomAccessFile)\s*\("),
             "resource_leak", "low", "Flux ouvert hors try-with-resources."),
    LineRule("tls-verify-disabled", frozenset({"go"}), re.compile(r"InsecureSkipVerify\s*:\s*true"),
             "security", "medium", "Vérification TLS désactivée."),
)

BALANCE_RULES: tuple[BalanceRule, ...] = (
    BalanceRule("timer-leak", frozenset(JS), re.compile(r"\bsetInterval\s*\("), re.compile(r"\bclearInterval\s*\("),
                "`setInterval` sans `clearInterval` correspondant : le timer survit au composant."),
    BalanceRule("listener-leak", frozenset(JS), re.compile(r"\.addEventListener\s*\("), re.compile(r"\.removeEventListener\s*\("),
                "`addEventListener` sans `removeEventListener` : les handlers (et leurs closures) restent en mémoire."),
    BalanceRule("subscription-leak", frozenset(JS), re.compile(r"\.subscribe\s*\("), re.compile(r"\.unsubscribe\s*\(|takeUntil|take\(1\)"),
                "Abonnement sans désabonnement : fuite mémoire classique (RxJS, stores)."),
    BalanceRule("goroutine-ticker-leak", frozenset({"go"}), re.compile(r"time\.NewTicker\s*\("), re.compile(r"\.Stop\s*\(\)"),
                "`time.NewTicker` sans `Stop()` : le ticker n'est jamais libéré."),
)


def scan_patterns(source: SourceFile) -> list[Finding]:
    if source.language is None:
        return []
    findings: list[Finding] = []
    lines = source.content.splitlines()
    line_rules = [r for r in LINE_RULES if source.language in r.languages]

    for line_no, line in enumerate(lines, start=1):
        if SUPPRESS_MARKER in line:
            continue
        for rule in line_rules:
            if rule.pattern.search(line):
                findings.append(Finding(rule.rule_id, rule.category, rule.severity,
                                        source.rel_path, line_no, rule.message, line.strip()[:200]))

    for rule in BALANCE_RULES:
        if source.language not in rule.languages:
            continue
        acquired = list(rule.acquire.finditer(source.content))
        released = len(rule.release.findall(source.content))
        if len(acquired) > released:
            first = acquired[released] if released < len(acquired) else acquired[0]
            line_no = source.content.count("\n", 0, first.start()) + 1
            findings.append(Finding(rule.rule_id, "memory_leak", "medium", source.rel_path, line_no,
                                    f"{rule.message} ({len(acquired)} acquis / {released} libérés)",
                                    lines[line_no - 1].strip()[:200]))
    return findings

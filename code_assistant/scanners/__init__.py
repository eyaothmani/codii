"""Scanners statiques (sans LLM) : secrets, fuites de ressources/mémoire, failles."""
from __future__ import annotations

import logging
from pathlib import Path

from code_assistant.loader import SourceFile, iter_source_files, language_for
from code_assistant.scanners.models import Finding
from code_assistant.scanners.patterns import scan_patterns
from code_assistant.scanners.python_ast import scan_python
from code_assistant.scanners.secrets import scan_secrets

logger = logging.getLogger(__name__)

__all__ = ["Finding", "scan_file", "scan_repository"]


def _incomplete(rel_path: str, reason: str, severity: str = "high") -> Finding:
    return Finding("scan-incomplete", "bug", severity, rel_path, 1, f"Fichier non analysé : {reason}.", "")


def scan_file(source: SourceFile) -> list[Finding]:
    """Les secrets sont gardés même si l'analyse du langage échoue ; l'échec devient une alerte."""
    findings = scan_secrets(source)
    analyze = scan_python if source.language == "python" else scan_patterns
    try:
        findings += analyze(source)
    except SyntaxError as exc:
        logger.warning("Syntaxe invalide dans %s : %s", source.rel_path, exc)
        findings.append(_incomplete(source.rel_path, f"syntaxe Python invalide, ligne {exc.lineno or 1}"))
    except Exception as exc:
        logger.exception("Analyse incomplète de %s", source.rel_path)
        findings.append(_incomplete(source.rel_path, f"l'analyse a échoué ({type(exc).__name__})"))
    return findings


def skipped_finding(rel_path: str, reason: str) -> Finding:
    """Un fichier de code non lu fait échouer `--fail-on high` ; un gros JSON ou texte reste un simple avis."""
    is_code = language_for(Path(rel_path)) not in (None, "markdown", "html")
    return _incomplete(rel_path, reason, "high" if is_code else "low")


def scan_repository(root: str | Path, max_file_bytes: int = 500_000) -> list[Finding]:
    findings: list[Finding] = []
    skipped: list[Finding] = []
    sources = iter_source_files(
        root, max_file_bytes, on_skip=lambda rel, reason: skipped.append(skipped_finding(rel, reason))
    )
    for source in sources:
        findings += scan_file(source)
    return sorted(findings + skipped, key=lambda f: f.sort_key)

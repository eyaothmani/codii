"""Extraction des symboles (classes, fonctions) et carte du dépôt."""
from __future__ import annotations

import ast
import logging
import re
from collections.abc import Iterable
from dataclasses import dataclass

from code_assistant.loader import SourceFile

logger = logging.getLogger(__name__)

GENERIC_SYMBOL_RE = re.compile(
    r"^[ \t]*(?:export[ \t]+)?(?:default[ \t]+)?(?:(?:public|private|protected|internal|static|"
    r"abstract|final|async|pub|override)[ \t]+)*"
    r"(class|interface|function|func|fn|def|struct|enum|trait|impl)[ \t]+"
    r"(?:\([^)]*\)[ \t]*)?([A-Za-z_]\w*)",
    re.MULTILINE,
)


@dataclass(frozen=True)
class Symbol:
    name: str
    kind: str
    start_line: int
    end_line: int


def _python_symbols(source: SourceFile) -> list[Symbol]:
    try:
        tree = ast.parse(source.content)
    except (SyntaxError, ValueError, RecursionError, MemoryError) as exc:
        logger.warning("AST impossible pour %s : %s", source.rel_path, exc)
        return []

    symbols: list[Symbol] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef):
            kind = "class"
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            kind = "def"
        else:
            continue
        symbols.append(Symbol(node.name, kind, node.lineno, node.end_lineno or node.lineno))
    return sorted(symbols, key=lambda s: s.start_line)


def _generic_symbols(source: SourceFile) -> list[Symbol]:
    symbols = []
    for match in GENERIC_SYMBOL_RE.finditer(source.content):
        line = source.content.count("\n", 0, match.start()) + 1
        symbols.append(Symbol(match.group(2), match.group(1), line, line))
    return symbols


def extract_symbols(source: SourceFile) -> list[Symbol]:
    if source.language == "python":
        return _python_symbols(source)
    if source.language in (None, "markdown", "html"):
        return []
    return _generic_symbols(source)


def build_repo_map(files: Iterable[SourceFile], max_chars: int = 60_000) -> tuple[str, bool]:
    """Retourne (carte texte, tronquée?)."""
    lines: list[str] = []
    size = 0
    for source in files:
        block = [f"{source.rel_path} ({source.language or 'texte'})"]
        block += [f"  - {s.kind} {s.name} (l.{s.start_line})" for s in extract_symbols(source)]
        text = "\n".join(block)
        if size + len(text) > max_chars:
            return "\n".join(lines), True
        lines.append(text)
        size += len(text) + 1
    return "\n".join(lines), False

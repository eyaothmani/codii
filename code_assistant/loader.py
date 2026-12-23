"""Parcours d'un dépôt et lecture des fichiers source (sans dépendance LangChain)."""
from __future__ import annotations

import logging
import os
import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from fnmatch import fnmatch
from pathlib import Path

from code_assistant.errors import IngestionError

logger = logging.getLogger(__name__)

# Valeurs compatibles avec langchain_text_splitters.Language.
LANGUAGE_BY_EXTENSION: dict[str, str] = {
    ".py": "python", ".js": "js", ".jsx": "js", ".mjs": "js", ".cjs": "js",
    ".ts": "ts", ".tsx": "ts", ".java": "java", ".kt": "kotlin", ".go": "go",
    ".rs": "rust", ".c": "c", ".h": "c", ".cpp": "cpp", ".hpp": "cpp", ".cc": "cpp",
    ".cs": "csharp", ".php": "php", ".rb": "ruby", ".swift": "swift", ".scala": "scala",
    ".lua": "lua", ".html": "html", ".md": "markdown", ".ps1": "powershell",
}
# Indexés sans splitter dédié : les fichiers de config sont une source fréquente de fuites.
PLAIN_EXTENSIONS = {
    ".json", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".conf", ".sql", ".sh",
    ".xml", ".properties", ".txt", ".env",
}
PLAIN_FILENAMES = {"Dockerfile", "Makefile", "docker-compose.yml", "Procfile"}
IGNORED_DIRS = {
    ".git", ".hg", ".svn", "node_modules", "__pycache__", ".venv", "venv", "env",
    "dist", "build", "target", ".next", ".nuxt", ".idea", ".vscode", ".chroma",
    ".mypy_cache", ".pytest_cache", ".tox", "coverage", "vendor",
    ".ruff_cache", "mlruns", "mlartifacts", ".codii",
}
IGNORED_FILES = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "Cargo.lock"}
BINARY_SNIFF_BYTES = 8192
ENV_TEMPLATE_SUFFIXES = (".example", ".sample", ".template", ".dist")


@dataclass(frozen=True)
class SourceFile:
    path: Path
    rel_path: str
    language: str | None  # None = texte brut (config, scripts…)
    content: str


def is_supported(path: Path) -> bool:
    name = path.name
    if name in IGNORED_FILES or name.endswith(".min.js"):
        return False
    return (
        path.suffix.lower() in LANGUAGE_BY_EXTENSION
        or path.suffix.lower() in PLAIN_EXTENSIONS
        or name in PLAIN_FILENAMES
        or name.startswith(".env")
    )


def is_env_file(path: Path) -> bool:
    """Fichier d'environnement réel (`.env`, `.env.local`, `prod.env`), hors modèles comme `.env.example`."""
    name = path.name.lower()
    return (name.startswith(".env") or name.endswith(".env")) and not name.endswith(ENV_TEMPLATE_SUFFIXES)


_SECONDARY = re.compile(
    r"(^|/)(tests?|__tests__|spec|fixtures|testdata|examples?|docs?)/"
    r"|(^|/)(test_[^/]*|[^/]*[._]test|[^/]*\.spec|conftest|changelog|changes|history)\.\w+$",
    re.IGNORECASE,
)


def is_secondary(rel_path: str) -> bool:
    """Tests, exemples, documentation, historique : utiles, mais ce n'est pas le code qui tourne."""
    return bool(_SECONDARY.search(rel_path))


def _is_inside_repo(path: Path, root: Path) -> bool:
    """Refuse liens symboliques, jonctions Windows et fichiers spéciaux : ils permettent de sortir du dépôt."""
    try:
        return not path.is_symlink() and path.is_file() and path.resolve().is_relative_to(root)
    except (OSError, RuntimeError):
        return False


def language_for(path: Path) -> str | None:
    return LANGUAGE_BY_EXTENSION.get(path.suffix.lower())


OnSkip = Callable[[str, str], None]


def _read_text(path: Path, max_bytes: int, skip: Callable[[str], None] = lambda _: None) -> str | None:
    try:
        size = path.stat().st_size
        if size > max_bytes:
            logger.warning("Ignoré (trop volumineux, %d octets) : %s", size, path)
            skip(f"trop volumineux ({size} octets, maximum {max_bytes})")
            return None
        data = path.read_bytes()
    except OSError as exc:
        logger.warning("Lecture impossible : %s (%s)", path, exc)
        skip("lecture impossible")
        return None

    if b"\x00" in data[:BINARY_SNIFF_BYTES]:
        return None
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        text = data.decode("latin-1")
    return text.replace("\r\n", "\n")  # même contenu et mêmes numéros de lignes sous Windows et Linux


def iter_source_files(
    root: str | Path,
    max_file_bytes: int = 500_000,
    exclude: tuple[str, ...] = (),
    on_skip: OnSkip | None = None,
) -> Iterator[SourceFile]:
    """`exclude` : motifs glob sur le chemin relatif (ex. `eval/*`), comme un .gitignore simplifié.

    `on_skip(chemin, raison)` est appelé pour chaque fichier supporté qui n'a pas pu être lu.
    """
    root_path = Path(root).resolve()
    if not root_path.is_dir():
        raise IngestionError(f"Dossier introuvable : {root_path}")

    for dirpath, dirnames, filenames in os.walk(root_path):
        dirnames[:] = sorted(
            d for d in dirnames if d not in IGNORED_DIRS and not d.endswith(".egg-info")
        )
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if not is_supported(path):
                continue
            rel_path = path.relative_to(root_path).as_posix()
            if any(fnmatch(rel_path, pattern) for pattern in exclude):
                continue
            if not _is_inside_repo(path, root_path):
                logger.warning("Ignoré (lien ou fichier spécial) : %s", path)
                continue
            content = _read_text(
                path, max_file_bytes, (lambda reason, rel=rel_path: on_skip(rel, reason)) if on_skip else lambda _: None
            )
            if content is None or not content.strip():
                continue
            yield SourceFile(
                path=path,
                rel_path=rel_path,
                language=language_for(path),
                content=content,
            )

import os
import time
from pathlib import Path

import pytest

from code_assistant.loader import SourceFile, is_env_file, iter_source_files
from code_assistant.scanners import scan_file
from code_assistant.scanners.secrets import redact_text

SECRET = "a8Fk2LmQ9zXw4Rt7"
PEM = "-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBg\n-----END PRIVATE KEY-----"


def test_redact_text_hides_every_secret_and_keeps_lines():
    text = f'a = 1\n{PEM}\ndb_password = "{SECRET}"; api_key = "Xk9#pQ2!vLm7"\nfin = 2'
    redacted = redact_text(text, is_config=False)
    assert not any(s in redacted for s in (SECRET, "Xk9#pQ2!vLm7", "MIIEvQ"))
    assert redacted.count("\n") == text.count("\n")
    assert redacted.startswith("a = 1\n") and redacted.endswith("\nfin = 2")


def test_redact_text_unquoted_values_only_in_config():
    assert SECRET not in redact_text(f"DB_PASSWORD={SECRET}", is_config=True)
    code = "password = hash_password(raw)"
    assert redact_text(code, is_config=False) == code


@pytest.mark.parametrize("name, expected", [
    (".env", True), (".env.local", True), ("prod.env", True), (".env.example", False), ("config.py", False),
])
def test_is_env_file(name, expected):
    assert is_env_file(Path(name)) is expected


def test_symlink_outside_repo_is_ignored(tmp_path: Path):
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "main.py").write_text("x = 1\n")
    (tmp_path / "prive.txt").write_text("confidentiel")
    try:
        os.symlink(tmp_path / "prive.txt", repo / "notes.txt")
    except OSError:
        pytest.skip("Création de liens symboliques non autorisée sur ce système.")
    assert [s.rel_path for s in iter_source_files(repo)] == ["main.py"]


@pytest.mark.parametrize("name, language, pattern", [
    ("a.txt", None, "a."),
    ("a.txt", None, "-eyJaaaaaaaaaa"),
    ("a.txt", None, "password"),
    ("a.txt", None, "a://b:"),
    ("a.js", "js", "exec('"),
    ("a.php", "php", "->query("),
])
def test_scan_time_stays_linear_on_hostile_line(name, language, pattern):
    content = (pattern * 500_000)[:500_000]
    start = time.perf_counter()
    scan_file(SourceFile(Path(name), name, language, content))
    assert time.perf_counter() - start < 10  # version non bornée : minutes à heures

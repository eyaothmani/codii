from pathlib import Path

from code_assistant.loader import SourceFile, iter_source_files
from code_assistant.scanners import scan_file, scan_repository
from code_assistant.scanners.secrets import redact_line


def _src(content: str, name: str = "app.py", language: str | None = "python") -> SourceFile:
    return SourceFile(Path(name), name, language, content)


def _rules(content: str, **kwargs) -> set[str]:
    return {f.rule_id for f in scan_file(_src(content, **kwargs))}


def test_detects_secrets_and_masks_value():
    code = 'AWS_KEY = "AKIAABCDEFGHIJKLMNOP"\ndb_password = "Xk9#pQ2!vLm7"\n'
    findings = scan_file(_src(code))
    assert {f.rule_id for f in findings} >= {"aws-access-key", "hardcoded-credential"}
    assert all("Xk9#pQ2!vLm7" not in f.snippet for f in findings)


def test_ignores_placeholders_and_env_lookups():
    code = 'password = os.getenv("DB_PASSWORD")\napi_key = "your_api_key_here"\n'
    assert not _rules(code)


def test_env_file_unquoted_values():
    rules = _rules("STRIPE_SECRET_KEY=a8Fk2LmQ9zXw4Rt7\n", name=".env", language=None)
    assert "hardcoded-credential" in rules


def test_unclosed_file_vs_with_block():
    leaky = "def f(p):\n    data = open(p).read()\n    return data\n"
    safe = "def f(p):\n    with open(p) as fh:\n        return fh.read()\n"
    assert "unclosed-resource" in _rules(leaky)
    assert "unclosed-resource" not in _rules(safe)


def test_manual_close_is_low_severity():
    code = "def f(p):\n    fh = open(p)\n    fh.read()\n    fh.close()\n"
    assert "manual-close" in _rules(code)


def test_memory_leaks_python():
    code = (
        "import functools\n_CACHE = {}\n"
        "class Repo:\n    @functools.lru_cache(maxsize=128)\n    def get(self, k):\n        return k\n"
        "def remember(k, v):\n    _CACHE[k] = v\n"
        "def add(item, bucket=[]):\n    bucket.append(item)\n"
    )
    assert _rules(code) >= {"method-cache-leak", "global-growth", "mutable-default"}


def test_security_python():
    code = (
        "import subprocess, pickle, yaml\n"
        "def run(cmd, raw, cur, uid):\n"
        "    subprocess.run(cmd, shell=True)\n"
        "    pickle.loads(raw)\n"
        "    yaml.load(raw)\n"
        "    cur.execute(f'SELECT * FROM users WHERE id={uid}')\n"
    )
    assert _rules(code) >= {"shell-injection", "unsafe-deserialization", "unsafe-yaml", "sql-injection"}


def test_sql_fstring_through_a_helper_is_flagged_once():
    code = "def f(lire, salle):\n    return lire(f\"SELECT * FROM r WHERE salle = '{salle}'\")\n"
    assert [f.rule_id for f in scan_file(_src(code))] == ["sql-injection"]
    direct = "def f(cur, x):\n    cur.execute(f'DELETE FROM r WHERE id = {x}')\n"
    assert [f.rule_id for f in scan_file(_src(direct))] == ["sql-injection"]


def test_sql_placeholders_and_sentences_are_not_flagged():
    safe = 'def f(cur, ids):\n    cur.fetch(f"SELECT * FROM r WHERE id IN ({\', \'.join(\'?\' * len(ids))})", ids)\n'
    assert "sql-injection" not in _rules(safe)
    assert not _rules("def f(n):\n    return f'Select the file {n}'\n")


def test_safe_yaml_not_flagged():
    assert "unsafe-yaml" not in _rules("import yaml\nyaml.load(x, Loader=yaml.SafeLoader)\n")


def test_js_listener_and_timer_leaks():
    code = "el.addEventListener('click', h);\nsetInterval(tick, 1000);\nel.innerHTML = userInput;\n"
    assert _rules(code, name="app.js", language="js") >= {"listener-leak", "timer-leak", "xss-sink"}


def test_nosec_suppresses():
    line = 'api_key = "a8Fk2LmQ9zXw4Rt7"'
    assert "hardcoded-credential" in _rules(line + "\n")
    assert not _rules(line + "  # nosec\n")


def test_unparsable_file_is_reported_and_keeps_its_secrets():
    secret = 'db_password = "Xk9#pQ2!vLm7"\n'
    assert _rules(secret + "def broken(:\n", name="bad.py") == {"hardcoded-credential", "scan-incomplete"}
    deep = secret + "x = " + "-" * 20_000 + "1\n"
    assert _rules(deep, name="deep.py") == {"hardcoded-credential", "scan-incomplete"}


def test_unread_code_file_is_reported(tmp_path: Path):
    (tmp_path / "gros.py").write_text("x = 1\n" * 50)
    (tmp_path / "gros.json").write_text(" " * 300)
    findings = scan_repository(tmp_path, max_file_bytes=100)
    assert [(f.file, f.rule_id, f.severity) for f in findings] == [
        ("gros.py", "scan-incomplete", "high"), ("gros.json", "scan-incomplete", "low"),
    ]


def test_tool_outputs_are_never_read(tmp_path: Path):
    for folder in ("mlruns", ".ruff_cache", ".codii"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "a.json").write_text("{}")
    assert list(iter_source_files(tmp_path)) == []


def test_redact_line_hides_secret():
    assert "AKIA" not in redact_line('key = "AKIAABCDEFGHIJKLMNOP"')


def test_scan_repository_skips_ignored_dirs(tmp_path: Path):
    (tmp_path / "node_modules").mkdir()
    (tmp_path / "node_modules" / "lib.js").write_text("eval(x)")
    (tmp_path / "main.py").write_text("eval(input())\n")
    (tmp_path / "image.py").write_bytes(b"\x00\x01binary")
    findings = scan_repository(tmp_path)
    assert [f.file for f in findings] == ["main.py"]
    assert [s.rel_path for s in iter_source_files(tmp_path)] == ["main.py"]


def test_exclude_patterns(tmp_path: Path):
    (tmp_path / "eval").mkdir()
    (tmp_path / "eval" / "questions.json").write_text("[]")
    (tmp_path / "main.py").write_text("x = 1\n")
    assert [s.rel_path for s in iter_source_files(tmp_path, exclude=("eval/*",))] == ["main.py"]

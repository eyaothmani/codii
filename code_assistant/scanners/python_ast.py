"""Analyse AST Python : fuites de ressources/mémoire, failles de sécurité, bugs courants."""
from __future__ import annotations

import ast
import re

from code_assistant.loader import SourceFile
from code_assistant.scanners.models import SUPPRESS_MARKER, Finding

RESOURCE_CALLS = {
    "open", "io.open", "socket.socket", "sqlite3.connect", "psycopg2.connect", "pymysql.connect",
    "urlopen", "urllib.request.urlopen", "tempfile.NamedTemporaryFile", "tempfile.TemporaryFile",
    "zipfile.ZipFile", "tarfile.open", "requests.Session", "httpx.Client", "httpx.AsyncClient",
    "aiohttp.ClientSession", "ThreadPoolExecutor", "ProcessPoolExecutor",
    "concurrent.futures.ThreadPoolExecutor", "multiprocessing.Pool", "subprocess.Popen",
}
CLOSE_METHODS = {"close", "shutdown", "terminate", "join", "kill", "__exit__"}
MANAGING_WRAPPERS = ("enter_context", "closing", "enter_async_context")
DESERIALIZERS = {"pickle.load", "pickle.loads", "marshal.load", "marshal.loads", "dill.load",
                 "dill.loads", "shelve.open", "jsonpickle.decode"}
SAFE_YAML_LOADERS = {"SafeLoader", "CSafeLoader", "yaml.SafeLoader", "yaml.CSafeLoader"}
REQUEST_FUNCS = {"requests.get", "requests.post", "requests.put", "requests.delete",
                 "requests.patch", "requests.request", "httpx.get", "httpx.post"}
CACHE_DECORATORS = {"lru_cache", "functools.lru_cache", "cache", "functools.cache"}
MUTABLE_FACTORIES = {"list", "dict", "set", "defaultdict", "collections.defaultdict", "OrderedDict"}
GROWTH_METHODS = {"append", "add", "update", "setdefault", "extend", "insert"}
SHRINK_METHODS = {"clear", "pop", "popitem", "remove", "discard"}


# Une vraie requête, pas une phrase qui commence par « Select ».
SQL_TEXT = re.compile(
    r"^\s*(?:SELECT\b.*\bFROM\b|INSERT\s+INTO\b|UPDATE\s+\S+\s+SET\b|DELETE\s+FROM\b)", re.IGNORECASE | re.DOTALL
)
SQL_MESSAGE = "Requête SQL construite par concaténation/f-string : utiliser des paramètres liés."


def dotted_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    if isinstance(node, ast.Call):
        return dotted_name(node.func)
    return ""


def _keyword(call: ast.Call, name: str) -> ast.expr | None:
    return next((kw.value for kw in call.keywords if kw.arg == name), None)


def _is_const(node: ast.AST | None, value: object) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


def _is_mutable_literal(node: ast.AST) -> bool:
    if isinstance(node, (ast.List, ast.Dict, ast.Set)):
        return True
    return isinstance(node, ast.Call) and dotted_name(node.func) in MUTABLE_FACTORIES


def _is_dynamic_string(node: ast.AST) -> bool:
    if isinstance(node, ast.JoinedStr):
        return True
    if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Mod)):
        return True
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format"


class _Analyzer(ast.NodeVisitor):
    def __init__(self, source: SourceFile, tree: ast.Module) -> None:
        self.source = source
        self.lines = source.content.splitlines()
        self.findings: list[Finding] = []
        for parent in ast.walk(tree):
            for child in ast.iter_child_nodes(parent):
                child._parent = parent  # type: ignore[attr-defined]

    # --- utilitaires ---
    def _add(self, node: ast.AST, rule_id: str, category: str, severity: str, message: str) -> None:
        line_no = getattr(node, "lineno", 1)
        line = self.lines[line_no - 1] if 0 < line_no <= len(self.lines) else ""
        if SUPPRESS_MARKER in line:
            return
        self.findings.append(Finding(rule_id, category, severity, self.source.rel_path,
                                     line_no, message, line.strip()[:200]))

    @staticmethod
    def _parent(node: ast.AST) -> ast.AST | None:
        return getattr(node, "_parent", None)

    def _enclosing_scope(self, node: ast.AST) -> ast.AST | None:
        current = self._parent(node)
        while current is not None and not isinstance(current, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
            current = self._parent(current)
        return current

    # --- fuites de ressources ---
    def _check_resource(self, node: ast.Call, name: str) -> None:
        parent = self._parent(node)
        if isinstance(parent, (ast.withitem, ast.Return, ast.Yield, ast.YieldFrom)):
            return
        if isinstance(parent, ast.Call) and dotted_name(parent.func).endswith(MANAGING_WRAPPERS):
            return
        # Ressource stockée sur self : cycle de vie géré par l'objet.
        if isinstance(parent, ast.Assign) and any(isinstance(t, ast.Attribute) for t in parent.targets):
            return

        target = None
        if isinstance(parent, ast.Assign) and len(parent.targets) == 1 and isinstance(parent.targets[0], ast.Name):
            target = parent.targets[0].id

        if target and self._is_closed_in_scope(node, target):
            self._add(node, "manual-close", "resource_leak", "low",
                      f"`{name}` fermé manuellement : fuite si une exception survient avant close(). Utiliser `with`.")
        else:
            self._add(node, "unclosed-resource", "resource_leak", "medium",
                      f"`{name}` ouvert sans `with` ni fermeture explicite (descripteur/connexion non libéré).")

    def _is_closed_in_scope(self, node: ast.AST, target: str) -> bool:
        scope = self._enclosing_scope(node)
        if scope is None:
            return False
        for sub in ast.walk(scope):
            if (isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute)
                    and sub.func.attr in CLOSE_METHODS
                    and isinstance(sub.func.value, ast.Name) and sub.func.value.id == target):
                return True
        return False

    # --- visiteurs ---
    def visit_Call(self, node: ast.Call) -> None:
        name = dotted_name(node.func)
        short = name.rsplit(".", 1)[-1]

        if name in RESOURCE_CALLS or short in {"ThreadPoolExecutor", "ProcessPoolExecutor"}:
            self._check_resource(node, name)

        if name in {"eval", "exec"}:
            self._add(node, "eval-exec", "security", "high",
                      f"`{name}()` exécute du code arbitraire si l'entrée est contrôlable.")
        elif name in DESERIALIZERS:
            self._add(node, "unsafe-deserialization", "security", "high",
                      f"`{name}` sur des données non fiables permet l'exécution de code.")
        elif name in {"yaml.load", "yaml.load_all"}:
            loader = _keyword(node, "Loader") or (node.args[1] if len(node.args) > 1 else None)
            if loader is None or dotted_name(loader) not in SAFE_YAML_LOADERS:
                self._add(node, "unsafe-yaml", "security", "high",
                          "`yaml.load` sans SafeLoader : utiliser `yaml.safe_load`.")
        elif name.startswith("subprocess.") and _is_const(_keyword(node, "shell"), True):
            self._add(node, "shell-injection", "security", "high",
                      "`shell=True` : injection de commande possible. Passer une liste d'arguments.")
        elif name in {"os.system", "os.popen"}:
            self._add(node, "shell-injection", "security", "medium",
                      f"`{name}` passe par le shell : préférer `subprocess.run([...])`.")
        elif name in {"hashlib.md5", "hashlib.sha1"} and not _is_const(_keyword(node, "usedforsecurity"), False):
            self._add(node, "weak-hash", "security", "low",
                      f"`{name}` est cassé pour un usage cryptographique (mots de passe, signatures).")
        elif name in REQUEST_FUNCS and _is_const(_keyword(node, "verify"), False):
            self._add(node, "tls-verify-disabled", "security", "medium",
                      "`verify=False` désactive la vérification TLS (attaque MITM).")

        if short in {"execute", "executemany", "raw"} and node.args and _is_dynamic_string(node.args[0]):
            self._add(node, "sql-injection", "security", "high", SQL_MESSAGE)

        self.generic_visit(node)

    def visit_JoinedStr(self, node: ast.JoinedStr) -> None:
        """Requête en f-string, même confiée à une fonction maison plutôt qu'à `execute` directement."""
        parts = [v.value if isinstance(v, ast.Constant) else "\0" for v in node.values]
        values = [ast.unparse(v.value) for v in node.values if isinstance(v, ast.FormattedValue)]
        # Emplacements générés (`IN ({", ".join("?" * n)})`) : la valeur elle-même reste passée à part.
        unsafe = [v for v in values if not re.search(r"""['"](?:\?|%s)""", v)]
        lines = {f.line for f in self.findings if f.rule_id == "sql-injection"}
        if unsafe and SQL_TEXT.match("".join(parts)) and not lines & {node.lineno, node.lineno - 1}:
            self._add(node, "sql-injection", "security", "high", SQL_MESSAGE)
        self.generic_visit(node)

    def _visit_function(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        defaults = [*node.args.defaults, *[d for d in node.args.kw_defaults if d is not None]]
        for default in defaults:
            if _is_mutable_literal(default):
                self._add(default, "mutable-default", "bug", "medium",
                          f"Argument par défaut mutable dans `{node.name}` : "
                          "partagé entre appels (état qui s'accumule).")

        in_class = isinstance(self._parent(node), ast.ClassDef)
        for deco in node.decorator_list:
            deco_name = dotted_name(deco)
            if deco_name not in CACHE_DECORATORS:
                continue
            if in_class:
                self._add(deco, "method-cache-leak", "memory_leak", "medium",
                          f"`@{deco_name}` sur la méthode `{node.name}` garde `self` en mémoire indéfiniment.")
            elif deco_name in {"cache", "functools.cache"} or (
                isinstance(deco, ast.Call) and _is_const(_keyword(deco, "maxsize"), None)
            ):
                self._add(deco, "unbounded-cache", "memory_leak", "low",
                          f"Cache illimité sur `{node.name}` : la mémoire croît avec chaque argument distinct.")
        self.generic_visit(node)

    visit_FunctionDef = _visit_function
    visit_AsyncFunctionDef = _visit_function

    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        broad = node.type is None or dotted_name(node.type) in {"Exception", "BaseException"}
        if broad and all(isinstance(stmt, ast.Pass) for stmt in node.body):
            self._add(node, "swallowed-exception", "bug", "low",
                      "Exception large ignorée silencieusement : les erreurs (et fuites) deviennent invisibles.")
        self.generic_visit(node)


def _check_global_growth(source: SourceFile, tree: ast.Module, analyzer: _Analyzer) -> None:
    """Conteneurs globaux qui grossissent dans des fonctions sans jamais être vidés."""
    containers: dict[str, ast.AST] = {}
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and _is_mutable_literal(stmt.value):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    containers[target.id] = stmt
        elif isinstance(stmt, ast.AnnAssign) and stmt.value and _is_mutable_literal(stmt.value):
            if isinstance(stmt.target, ast.Name):
                containers[stmt.target.id] = stmt
    if not containers:
        return

    grows: set[str] = set()
    shrinks: set[str] = set()
    for func in ast.walk(tree):
        if not isinstance(func, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        for node in ast.walk(func):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
                owner = node.func.value
                if isinstance(owner, ast.Name) and owner.id in containers:
                    if node.func.attr in GROWTH_METHODS:
                        grows.add(owner.id)
                    elif node.func.attr in SHRINK_METHODS:
                        shrinks.add(owner.id)
            elif isinstance(node, (ast.Assign, ast.Delete)):
                targets = node.targets
                for target in targets:
                    if isinstance(target, ast.Subscript) and isinstance(target.value, ast.Name):
                        bucket = shrinks if isinstance(node, ast.Delete) else grows
                        if target.value.id in containers:
                            bucket.add(target.value.id)

    for name in sorted(grows - shrinks):
        analyzer._add(containers[name], "global-growth", "memory_leak", "low",
                      f"`{name}` (global) grossit dans des fonctions sans jamais être vidé : fuite mémoire probable.")


def scan_python(source: SourceFile) -> list[Finding]:
    """Laisse remonter les erreurs d'analyse : `scan_file` les signale au lieu de les taire."""
    tree = ast.parse(source.content)
    analyzer = _Analyzer(source, tree)
    analyzer.visit(tree)
    _check_global_growth(source, tree, analyzer)
    return analyzer.findings

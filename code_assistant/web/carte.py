"""Carte des modules : regroupe les fichiers, lit les imports, place le résultat sur une grille de 3 colonnes."""
from __future__ import annotations

import ast
import posixpath
import re
from collections import defaultdict
from collections.abc import Iterable
from pathlib import PurePosixPath

from code_assistant.loader import SourceFile, is_secondary

MAX_MODULES = 12
COLONNES = 3
AUTRES = "autres"
_JS_IMPORT = re.compile(r"""(?:\bfrom\s*|\bimport\s*\(?\s*|\brequire\s*\(\s*)["'](\.{1,2}/[^"']{1,200})["']""")
_JAVA_IMPORT = re.compile(r"^\s*import\s+(?:static\s+)?([\w.]{1,200})", re.M)
_JS_SUFFIXES = ("", ".ts", ".tsx", ".js", ".jsx", ".mjs", "/index.ts", "/index.tsx", "/index.js")


def _python_imports(source: SourceFile) -> Iterable[tuple[str, ...]]:
    """Noms possibles de chaque import, du plus précis au plus général : `a/b/c`, puis `a/b`."""
    try:
        tree = ast.parse(source.content)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return
    folder = PurePosixPath(source.rel_path).parent.parts
    # Les imports réservés au typage n'existent pas à l'exécution : ils ne créent pas de dépendance.
    typing_only = {
        id(child) for node in ast.walk(tree)
        if isinstance(node, ast.If) and ast.unparse(node.test).endswith("TYPE_CHECKING")
        for statement in node.body for child in ast.walk(statement)
    }
    for node in ast.walk(tree):
        if id(node) in typing_only:
            continue
        if isinstance(node, ast.Import):
            for alias in node.names:
                yield (alias.name.replace(".", "/"),)
        elif isinstance(node, ast.ImportFrom):
            base = (node.module or "").replace(".", "/")
            if node.level:
                parents = folder[: len(folder) - node.level + 1]
                base = "/".join([*parents, base] if base else parents)
            for alias in node.names:
                yield (f"{base}/{alias.name}", base) if base else (alias.name,)


def dependances(sources: list[SourceFile]) -> dict[str, set[str]]:
    """{fichier: fichiers du dépôt qu'il importe}, pour Python, JavaScript/TypeScript, Java et Kotlin."""
    paths = {s.rel_path for s in sources}
    by_stem: dict[str, list[str]] = defaultdict(list)
    for path in paths:
        stem = path.rsplit(".", 1)[0]
        stem = stem.removesuffix("/__init__")
        by_stem[stem.rsplit("/", 1)[-1]].append(path)

    def by_module(name: str, origin: str) -> str | None:
        """`a/b/c` désigne le fichier dont le chemin finit par a/b/c, au plus près de celui qui l'importe."""
        name = name.strip("/")
        candidates = []
        for path in by_stem.get(name.rsplit("/", 1)[-1], []):
            stem = path.rsplit(".", 1)[0].removesuffix("/__init__")
            if stem == name or stem.endswith("/" + name):
                candidates.append(path)
        return min(candidates, key=lambda p: (-len(posixpath.commonpath([p, origin])), len(p)), default=None)

    result: dict[str, set[str]] = {}
    for source in sources:
        found: set[str] = set()
        if source.language == "python":
            for names in _python_imports(source):
                hit = next((t for n in names if (t := by_module(n, source.rel_path)) and t.endswith(".py")), None)
                if hit:
                    found.add(hit)
        elif source.language in {"js", "ts"}:
            for raw in _JS_IMPORT.findall(source.content):
                target = posixpath.normpath(posixpath.join(posixpath.dirname(source.rel_path), raw))
                stripped = re.sub(r"\.jsx?$", "", target)
                hit = next((c for base in (target, stripped) for s in _JS_SUFFIXES if (c := base + s) in paths), None)
                if hit:
                    found.add(hit)
        elif source.language in {"java", "kotlin"}:
            names = (n.replace(".", "/") for n in _JAVA_IMPORT.findall(source.content))
            found = {t for n in names if (t := by_module(n, source.rel_path))}
        result[source.rel_path] = found - {source.rel_path}
    return result


def _regrouper(chemins: list[str]) -> dict[str, str]:
    """{fichier: module}. Descend dans le dossier unique (src/, paquet principal) avant de couper."""
    prefix: tuple[str, ...] = ()
    while True:
        firsts = {PurePosixPath(c).parts[len(prefix)] for c in chemins}
        if len(firsts) != 1 or any(len(PurePosixPath(c).parts) == len(prefix) + 1 for c in chemins):
            break
        prefix += (firsts.pop(),)

    def cut(chemin: str) -> str:
        first, *rest = PurePosixPath(chemin).parts[len(prefix):]
        if rest:
            return first
        stem = first.rsplit(".", 1)[0]
        return prefix[-1] if prefix and stem in {"__init__", "index"} else stem

    groups = {c: cut(c) for c in chemins}
    # Un seul gros paquet à côté de fichiers isolés : on montre l'intérieur du paquet.
    sizes = defaultdict(int)
    for g in groups.values():
        sizes[g] += 1
    biggest = max(sizes, key=lambda g: sizes[g])
    if 1 < len(sizes) <= 3 and sizes[biggest] >= 3:
        groups.update(_regrouper([c for c, g in groups.items() if g == biggest]))
    return groups


def _cycles(graph: dict[str, set[str]]) -> list[list[str]]:
    """Composantes fortement connexes d'au moins deux modules (Kosaraju, sans récursion)."""
    order: list[str] = []
    seen: set[str] = set()
    for root in sorted(graph):
        if root in seen:
            continue
        seen.add(root)
        stack = [(root, iter(sorted(graph[root])))]
        while stack:
            node, children = stack[-1]
            child = next((c for c in children if c not in seen), None)
            if child is None:
                order.append(node)
                stack.pop()
            else:
                seen.add(child)
                stack.append((child, iter(sorted(graph[child]))))
    reverse: dict[str, set[str]] = defaultdict(set)
    for node, targets in graph.items():
        for target in targets:
            reverse[target].add(node)
    groups, done = [], set()
    for root in reversed(order):
        if root in done:
            continue
        group, stack = [], [root]
        done.add(root)
        while stack:
            node = stack.pop()
            group.append(node)
            for previous in reverse[node] - done:
                done.add(previous)
                stack.append(previous)
        if len(group) > 1:
            groups.append(sorted(group))
    return groups


def _placer(graph: dict[str, set[str]], cycles: list[list[str]]) -> dict[str, tuple[int, int]]:
    """Celui qui utilise est au-dessus de ce qu'il utilise. Au plus 3 modules par rangée."""
    component = {m: i for i, c in enumerate(cycles) for m in c}
    level = dict.fromkeys(graph, 0)
    for _ in graph:
        changed = False
        for node, targets in graph.items():
            for target in targets:
                same_cycle = node in component and component.get(target) == component[node]
                if not same_cycle and level[target] <= level[node]:
                    level[target] = level[node] + 1
                    changed = True
        if not changed:
            break
    layers: dict[int, list[str]] = defaultdict(list)
    for node, value in level.items():
        layers[value].append(node)
    positions: dict[str, tuple[int, int]] = {}
    row = 0
    for value in sorted(layers):
        nodes = sorted(layers[value], key=lambda n: (-sum(n in t for t in graph.values()) - len(graph[n]), n))
        for start in range(0, len(nodes), COLONNES):
            line = nodes[start:start + COLONNES]
            columns = {1: [1], 2: [0, 2], 3: [1, 0, 2]}[len(line)]
            for node, column in zip(line, columns, strict=True):
                positions[node] = (column, row)
            row += 1
    return positions


def construire(sources: list[SourceFile]) -> tuple[list[dict], list[list[str]]]:
    """(modules pour l'interface, cycles). Tests, documentation et configuration restent hors de la carte."""
    code = [s for s in sources if s.language not in (None, "markdown", "html") and not is_secondary(s.rel_path)]
    if not code:
        code = [s for s in sources if not is_secondary(s.rel_path)][:MAX_MODULES] or sources[:MAX_MODULES]
    if not code:
        return [], []
    groups = _regrouper([s.rel_path for s in code])
    imports = dependances(code)

    def graph_of(mapping: dict[str, str]) -> dict[str, set[str]]:
        graph: dict[str, set[str]] = {m: set() for m in mapping.values()}
        for path, targets in imports.items():
            for target in targets:
                if mapping[path] != mapping[target]:
                    graph[mapping[path]].add(mapping[target])
        return graph

    graph = graph_of(groups)
    cycles = _cycles(graph)
    if len(graph) > MAX_MODULES:
        weight = {m: len(graph[m]) + sum(m in t for t in graph.values()) for m in graph}
        count = defaultdict(int)
        for m in groups.values():
            count[m] += 1
        kept = set(sorted(graph, key=lambda m: (-weight[m], -count[m], m))[: MAX_MODULES - 1])
        groups = {p: (m if m in kept else AUTRES) for p, m in groups.items()}
        graph = graph_of(groups)
    positions = _placer(graph, _cycles(graph))
    files: dict[str, list[str]] = defaultdict(list)
    for path, module in groups.items():
        files[module].append(path)
    modules = []
    for module, (column, row) in sorted(positions.items(), key=lambda item: (item[1][1], item[1][0])):
        n = len(files[module])
        modules.append({
            "id": module, "role": files[module][0] if n == 1 else f"{n} fichiers",
            "colonne": column, "rangee": row, "fichiers": files[module], "depend": sorted(graph[module]),
        })
    return modules, cycles

"""Interface web : clonage remplacé par une copie locale, aucun réseau ni modèle."""
import json
import shutil
import time
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("langchain_chroma")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.language_models.fake_chat_models import FakeListChatModel  # noqa: E402

from code_assistant.errors import RepositoryError  # noqa: E402
from code_assistant.loader import SourceFile, iter_source_files  # noqa: E402
from code_assistant.web import analyses, carte, github, questions, rapport, regles, routes  # noqa: E402
from tests.test_tracking import _settings  # noqa: E402

SECRET = "Xk9#pQ2!vLm7"


@pytest.fixture
def depot(tmp_path: Path) -> Path:
    root = tmp_path / "origine"
    (root / "app").mkdir(parents=True)
    (root / "app" / "__init__.py").write_text("")
    (root / "app" / "config.py").write_text(f'DB_PASSWORD = "{SECRET}"\n')
    (root / "app" / "db.py").write_text("from app import config\n\n\ndef ouvrir_connexion():\n    return config\n")
    (root / "app" / "routes.py").write_text(
        "from app.db import ouvrir_connexion\n\n\ndef commandes(cur, uid):\n    ouvrir_connexion()\n"
        "    cur.execute(f'SELECT * FROM commandes WHERE client = {uid}')\n")
    return root


@pytest.fixture
def client(tmp_path: Path, depot: Path, monkeypatch) -> TestClient:
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)

    def clone(ref, dest, max_bytes, timeout_s, check=lambda: None):
        if ref.name == "prive":
            raise RepositoryError("Dépôt privé ou introuvable.")
        shutil.copytree(depot, dest)
        return "abc1234"

    monkeypatch.setattr(github, "clone", clone)
    settings = replace(_settings(tmp_path, enabled=False), retrieval_mode="bm25", data_dir=tmp_path / "data",
                       web_analyses_per_hour=4, web_llm_calls_per_hour=2)
    app = FastAPI()
    statique = tmp_path / "dist"
    (statique / "assets").mkdir(parents=True)
    (statique / "index.html").write_text("<title>Codii</title>")
    (tmp_path / "hors.txt").write_text("privé")
    routes.installer(app, settings, statique)
    return TestClient(app)


def _analyser(client: TestClient, nom: str = "boutique") -> list[dict]:
    analyse = client.post("/web/analyses", json={"url": f"https://github.com/atelier/{nom}"}).json()
    for _ in range(200):
        evenements = client.get(f"/web/analyses/{analyse['id']}").json()["evenements"]
        if evenements and evenements[-1]["type"] in {"fin", "echec", "annulee"}:
            return evenements
        time.sleep(0.05)
    raise AssertionError("analyse sans fin")


@pytest.mark.parametrize("url, attendu", [
    ("https://github.com/pallets/flask", ("pallets", "flask")),
    ("github.com/pallets/flask.git/", ("pallets", "flask")),
])
def test_parse_url(url, attendu):
    ref = github.parse_url(url)
    assert (ref.owner, ref.name) == attendu


@pytest.mark.parametrize("url", [
    "https://gitlab.com/a/b", "https://github.com/a", "file:///etc", "https://github.com.pirate.io/a/b",
    "https://github.com/a/b/../../c", "https://user:mdp@github.com/a/b", "https://github.com/--upload-pack=x/b",
    "https://github.com/a/..", "ext::sh -c id",
])
def test_parse_url_refuses_everything_else(url):
    with pytest.raises(RepositoryError):
        github.parse_url(url)


def test_git_environment_has_no_secret(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "cle")
    monkeypatch.setenv("GITHUB_TOKEN", "jeton")
    env = github._git_env(tmp_path)
    assert not {"ANTHROPIC_API_KEY", "GITHUB_TOKEN"} & set(env) and env["HOME"] == str(tmp_path)


def test_full_journey(client):
    evenements = _analyser(client)
    assert evenements[-1]["type"] == "fin"
    assert [e["etape"] for e in evenements if e["type"] == "etape"] == ["Clonage", "Scan", "Indexation", "Rapport"]
    depot_id = evenements[-1]["depot"]

    data = client.get(f"/web/depots/{depot_id}").json()
    assert {"Identifiant codé en dur", "Requête SQL assemblée à la main"} <= {a["titre"] for a in data["alertes"]}
    assert data["scores"]["Sécurité"] < data["scores"]["Architecture"] == 100
    modules = {m["id"]: m for m in data["modules"]}
    assert modules["routes"]["depend"] == ["db"] and modules["db"]["depend"] == ["config"]
    assert modules["routes"]["rangee"] < modules["db"]["rangee"] < modules["config"]["rangee"]
    assert client.get("/web/depots").json()[0]["id"] == depot_id

    # Le secret n'apparaît nulle part : ni rapport, ni événements, ni fichier affiché.
    config = client.get(f"/web/depots/{depot_id}/fichier", params={"chemin": "app/config.py"}).json()["contenu"]
    assert "[secret masqué]" in config
    assert SECRET not in json.dumps([evenements, data, config], ensure_ascii=False)


def test_question_without_model_returns_passages(client):
    depot_id = _analyser(client)[-1]["depot"]
    lignes = client.post(f"/web/depots/{depot_id}/questions", json={"question": "Qui ouvre la connexion ?"}).text
    fin = json.loads(lignes.strip().split("\n")[-1])
    assert fin["statut"] == "ok" and fin["sources"][0]["fichier"] == "app/db.py"


@pytest.mark.parametrize("reponse, statut", [
    ('La connexion est ouverte par une fonction.\n===SOURCES===\n'
     '[{"fichier": "app/db.py", "debut": 4, "fin": 99, "note": "Ouverture"},'
     ' {"fichier": "invente.py", "debut": 1, "fin": 2, "note": "x"}]', "ok"),
    ("J'affirme sans rien citer.", "sans-preuve"),
    ('Inventé.\n===SOURCES===\n[{"fichier": "invente.py", "debut": 1, "fin": 2, "note": "x"}]', "sans-preuve"),
    ("===AUCUNE PREUVE===", "sans-preuve"),
])
def test_answer_is_kept_only_with_real_citations(client, monkeypatch, reponse, statut):
    depot_id = _analyser(client)[-1]["depot"]
    monkeypatch.setattr(questions, "llm_available", lambda _: True)
    monkeypatch.setattr(questions, "get_llm", lambda *_: FakeListChatModel(responses=[reponse]))
    brut = client.post(f"/web/depots/{depot_id}/questions", json={"question": "Qui ouvre la connexion ?"}).text
    evenements = [json.loads(x) for x in brut.strip().split("\n")]
    assert evenements[-1]["statut"] == statut
    assert "===" not in "".join(e.get("delta", "") for e in evenements)
    if statut == "ok":
        assert evenements[-1]["sources"] == [{"fichier": "app/db.py", "debut": 4, "fin": 5, "note": "Ouverture"}]


def test_fix_must_touch_the_reported_lines(client, monkeypatch, tmp_path):
    depot_id = _analyser(client)[-1]["depot"]
    monkeypatch.setattr(questions, "get_llm", lambda *_: FakeListChatModel(responses=[
        '{"debut": 6, "fin": 6, "code": "    cur.execute(sql, (uid,))"}']))
    monkeypatch.setattr(routes, "llm_available", lambda _: True)
    alertes = client.get(f"/web/depots/{depot_id}").json()["alertes"]
    sql = next(a for a in alertes if a["titre"].startswith("Requête"))
    assert client.post(f"/web/depots/{depot_id}/alertes/{sql['id']}/correctif").json()["debut"] == 6
    gardee = next(a for a in client.get(f"/web/depots/{depot_id}").json()["alertes"] if a["id"] == sql["id"])
    assert gardee["correctif"].strip().startswith("cur.execute(sql")


def test_private_repository_message_and_quota(client):
    assert _analyser(client, "prive")[-1] == {"type": "echec", "message": "Dépôt privé ou introuvable."}
    codes = [client.post("/web/analyses", json={"url": "github.com/a/prive"}).status_code for _ in range(4)]
    assert codes == [202, 202, 202, 429]


@pytest.mark.parametrize("chemin", ["../rapport.json", "/etc/passwd", "app/inconnu.py", "a\0b"])
def test_file_route_only_serves_analysed_files(client, chemin):
    depot_id = _analyser(client)[-1]["depot"]
    assert client.get(f"/web/depots/{depot_id}/fichier", params={"chemin": chemin}).status_code == 404


def test_unknown_or_hostile_repository_id(client):
    for depot_id in ("inconnu", "..", "%2e%2e%2fdata"):
        assert "note" not in client.get(f"/web/depots/{depot_id}").text


def test_static_pages(client):
    assert "Codii" in client.get("/depot/abc/questions").text
    assert "privé" not in client.get("/..%2fhors.txt").text
    reponse = client.get("/")
    assert "default-src 'self'" in reponse.headers["content-security-policy"]


def test_old_reports_are_pruned(client, tmp_path):
    depots = analyses.Depots(replace(_settings(tmp_path, enabled=False), retrieval_mode="bm25", data_dir=tmp_path / "d",
                                     web_max_repos=1))
    for i in range(3):
        depots.dossier(f"r{i}").mkdir(parents=True)
        depots.ecrire({"version": analyses.VERSION, "id": f"r{i}", "proprietaire": "a", "nom": "b", "description": "",
                       "note": 1, "date": i, "alertes": [], "nombre_alertes": 0})
    depots.elaguer()
    assert [d["id"] for d in depots.liste()] == ["r2"]


def test_imports_cycles_and_layout(tmp_path):
    fichiers = {"src/a.ts": "import { b } from './b'", "src/b.ts": "import './a'", "src/c/index.ts": "import '../a.js'"}
    for nom, contenu in fichiers.items():
        (tmp_path / nom).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / nom).write_text(contenu)
    modules, cycles = carte.construire(list(iter_source_files(tmp_path)))
    assert cycles == [["a", "b"]]
    assert len({(m["colonne"], m["rangee"]) for m in modules}) == len(modules) == 3


@pytest.mark.parametrize("regle, ligne, attendu", [
    ("hardcoded-credential", 'db_password = "abc"  # test', 'db_password = os.environ["DB_PASSWORD"]  # test'),
    ("hardcoded-credential", 'connect(password="abc")', None),
    ("unsafe-yaml", "    x = yaml.load(f, Loader=yaml.Loader)", "    x = yaml.safe_load(f)"),
    ("tls-verify-disabled", "requests.get(u, verify=False)", "requests.get(u)"),
])
def test_automatic_fixes(regle, ligne, attendu):
    assert regles.correctif_automatique(regle, "python", ligne) == attendu


def test_critical_alert_caps_the_score_whatever_the_size():
    alerte = rapport._alerte("private-key", "Critique", "a.pem", 1, "")
    note, scores = rapport.noter([alerte], lignes=1_000_000)
    assert note <= 55 and scores["Sécurité"] <= 40
    assert rapport.noter([], 100)[0] == 100


def test_every_scanner_rule_is_explained():
    import re

    code = "".join(p.read_text(encoding="utf-8") for p in Path("code_assistant/scanners").glob("*.py"))
    ids = set(re.findall(r'(?:Rule\(|_add\(\w+, |^    \()"([a-z][a-z0-9-]+)"', code, re.M))
    assert len(ids) > 25 and ids <= set(regles.REGLES)
    assert all(r.detection and r.solution for r in regles.REGLES.values())


def test_test_files_are_reported_with_reduced_severity():
    source = SourceFile(Path("tests/a.py"), "tests/a.py", "python", "eval(x)\n")
    from code_assistant.scanners import scan_file

    assert rapport.depuis_finding(scan_file(source)[0], source).severite == "Faible"


def test_excerpts_grow_to_the_whole_function():
    code = "import os\n\n\ndef longue():\n" + "    x = 1\n" * 30 + "    return x\n"
    source = SourceFile(Path("a.py"), "a.py", "python", code)
    extraits = [{"fichier": "a.py", "debut": 10, "fin": 12}, {"fichier": "a.py", "debut": 30, "fin": 31}]
    assert questions.completer(extraits, {"a.py": source}) == [{"fichier": "a.py", "debut": 4, "fin": 35}]


CRITERES = """Exigences
- Aucun mot de passe dans le code
- Le projet contient des tests
- La connexion est ouverte
  dans une fonction dédiée
"""


def _pdf(texte: str) -> bytes:
    """PDF minimal d'une page, une ligne de texte par ligne."""
    dessin = "BT /F1 12 Tf 40 780 Td 16 TL " + " ".join(f"({x}) Tj T*" for x in texte.splitlines()) + " ET"
    objets = [
        "<< /Type /Catalog /Pages 2 0 R >>", "<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R "
        "/Resources << /Font << /F1 5 0 R >> >> >>",
        f"<< /Length {len(dessin)} >>\nstream\n{dessin}\nendstream",
        "<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    corps, positions = "%PDF-1.4\n", []
    for i, objet in enumerate(objets, start=1):
        positions.append(len(corps))
        corps += f"{i} 0 obj\n{objet}\nendobj\n"
    table = "".join(f"{p:010d} 00000 n \n" for p in positions)
    return (f"{corps}xref\n0 6\n0000000000 65535 f \n{table}trailer\n<< /Size 6 /Root 1 0 R >>\n"
            f"startxref\n{len(corps)}\n%%EOF\n").encode()


def _verifier(client, data: bytes) -> list[dict]:
    depot_id = _analyser(client)[-1]["depot"]
    brut = client.post(f"/web/depots/{depot_id}/criteres", content=data)
    return [json.loads(x) for x in brut.text.strip().split("\n")] if brut.status_code == 200 else [brut.json()]


def test_criteria_from_pdf_without_model(client):
    pytest.importorskip("pypdf")
    evenements = _verifier(client, _pdf(
        "Exigences\n- Aucun mot de passe dans le code\n- La connexion est dans une fonction"))
    assert [c["titre"] for c in evenements[0]["criteres"]] == [
        "Aucun mot de passe dans le code", "La connexion est dans une fonction"]
    verdicts = [e for e in evenements if e["type"] == "verdict"]
    assert {v["verdict"] for v in verdicts} == {"inverifiable"} and all(v["sources"] for v in verdicts)
    assert evenements[-1] == {"type": "fin", "message": ""}


def test_criteria_split_joins_wrapped_lines():
    from code_assistant.web.criteres import decouper

    assert [c["titre"] for c in decouper(CRITERES)] == [
        "Aucun mot de passe dans le code", "Le projet contient des tests",
        "La connexion est ouverte dans une fonction dédiée"]
    assert [c["titre"] for c in decouper("1. Le code est testé.\nPerformance\n2. La page est rapide.")] == [
        "Le code est testé.", "La page est rapide."]


def test_reported_line_counts_as_a_proof(client, monkeypatch):
    from code_assistant.web import criteres

    monkeypatch.setattr(criteres, "llm_available", lambda _: True)
    monkeypatch.setattr(criteres, "extraire", lambda *_: [{"titre": "zzz", "detail": ""}])  # aucun extrait trouvé
    monkeypatch.setattr(criteres, "get_llm", lambda *_: FakeListChatModel(responses=[
        '{"verdict": "non", "explication": "x", '
        '"sources": [{"fichier": "app/routes.py", "debut": 6, "fin": 6, "note": "SQL"}]}'
    ]))
    recu = next(e for e in _verifier(client, CRITERES.encode()) if e["type"] == "verdict")
    assert recu["sources"] == [{"fichier": "app/routes.py", "debut": 6, "fin": 6, "note": "SQL"}]


@pytest.mark.parametrize("reponse, verdict, nombre", [
    ('{"verdict": "respecte", "explication": "Oui.", "sources": [{"fichier": "app/db.py", "debut": 4, "fin": 5}]}',
     "respecte", 1),
    ('{"verdict": "respecte", "explication": "Oui.", "sources": []}', "inverifiable", 0),
    ('{"verdict": "respecte", "explication": "Oui.", "sources": [{"fichier": "invente.py", "debut": 1, "fin": 2}]}',
     "inverifiable", 0),
    ('{"verdict": "non", "explication": "Absent.", "amelioration": "Ajouter.", "sources": []}', "non", 0),
    ("n'importe quoi", "inverifiable", 0),
])
def test_verdict_needs_a_real_proof(client, monkeypatch, reponse, verdict, nombre):
    from code_assistant.web import criteres

    monkeypatch.setattr(criteres, "llm_available", lambda _: True)
    monkeypatch.setattr(criteres, "extraire", lambda *_: [{"titre": "Ouvrir la connexion", "detail": ""}])
    monkeypatch.setattr(criteres, "get_llm", lambda *_: FakeListChatModel(responses=[reponse]))
    recu = next(e for e in _verifier(client, CRITERES.encode()) if e["type"] == "verdict")
    assert recu["verdict"] == verdict and len(recu["sources"]) == nombre


@pytest.mark.parametrize("data, attendu", [
    (b"%PDF-1.4 casse", "PDF"), (b"\xff\xfe\x00binaire", "ni un PDF"), (b"  ", "Aucun texte"),
])
def test_unreadable_document(client, data, attendu):
    assert attendu in _verifier(client, data)[-1]["message"]


def test_document_size_is_limited(client):
    assert "5 Mo" in _verifier(client, b"a" * 5_000_001)[0]["detail"]


def test_typing_imports_are_not_dependencies(tmp_path):
    (tmp_path / "a.py").write_text("from typing import TYPE_CHECKING\nif TYPE_CHECKING:\n    import b\n")
    (tmp_path / "b.py").write_text("import a\n")
    modules, cycles = carte.construire(list(iter_source_files(tmp_path)))
    assert cycles == [] and {m["id"]: m["depend"] for m in modules} == {"a": [], "b": ["a"]}

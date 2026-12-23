"""Nécessite la pile RAG (requirements.txt) : exécuté par le job `rag-eval` de la CI."""
from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("langchain_chroma")
pytest.importorskip("fastapi")
pytest.importorskip("httpx")

from fastapi.testclient import TestClient  # noqa: E402
from langchain_core.embeddings import DeterministicFakeEmbedding  # noqa: E402

from code_assistant import api, chains, indexer  # noqa: E402
from code_assistant.scanners import scan_repository  # noqa: E402
from tests.test_tracking import _settings  # noqa: E402

KEY = "k" * 32
SECRET = "a8Fk2LmQ9zXw4Rt7"
ROUTES = ["/ingest", "/ask", "/explain", "/overview", "/scan", "/audit"]


@pytest.fixture
def client(tmp_path: Path, monkeypatch) -> TestClient:
    (tmp_path / "repo").mkdir()
    settings = replace(_settings(tmp_path, enabled=False), allowed_root=tmp_path.resolve(), api_key=KEY)
    monkeypatch.setattr(api, "get_settings", lambda: settings)
    return TestClient(api.app)


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "mauvaise"}])
def test_routes_require_key(client, route, headers):
    assert client.post(route, json={"repo_path": "repo", "question": "test"}, headers=headers).status_code == 401


def test_every_post_route_is_covered(client):
    paths = client.get("/openapi.json").json()["paths"]
    assert {p for p, ops in paths.items() if "post" in ops} == set(ROUTES)


def test_valid_key_and_public_health(client):
    assert client.get("/health").status_code == 200
    assert client.post("/scan", json={"repo_path": "repo"}, headers={"X-API-Key": KEY}).status_code == 200


def test_missing_server_key_closes_api(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "get_settings", lambda: _settings(tmp_path, enabled=False))
    response = TestClient(api.app).post("/scan", json={"repo_path": "."}, headers={"X-API-Key": ""})
    assert response.status_code == 503


@pytest.mark.parametrize("path", ["../", "/etc"])
def test_path_outside_allowed_root(client, path):
    assert client.post("/scan", json={"repo_path": path}, headers={"X-API-Key": KEY}).status_code == 403


def test_index_never_contains_secrets(tmp_path, monkeypatch):
    monkeypatch.setattr(indexer, "get_embeddings", lambda _: DeterministicFakeEmbedding(size=8))
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / ".env").write_text(f"DB_PASSWORD={SECRET}\n")
    (repo / "app.py").write_text(f'db_password = "{SECRET}"\n\ndef connect():\n    return 1\n')
    settings = _settings(tmp_path, enabled=False)
    assert indexer.ingest_repository(repo, settings).files == 1
    stored = indexer.load_index(repo, settings).get()
    assert stored["documents"] and SECRET not in "".join(stored["documents"])
    assert "connect" in stored["metadatas"][0]["symbols"]


def test_audit_excerpt_hides_multiline_private_key(tmp_path):
    (tmp_path / "key.txt").write_text("-----BEGIN PRIVATE KEY-----\nMIIEvQIBADANBg\n-----END PRIVATE KEY-----\n")
    finding = scan_repository(tmp_path)[0]
    assert "MIIEvQ" not in chains._finding_with_context(finding, tmp_path)

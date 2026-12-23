from dataclasses import replace
from pathlib import Path

import pytest

pytest.importorskip("langchain_chroma")

from langchain_core.documents import Document  # noqa: E402
from langchain_core.embeddings import DeterministicFakeEmbedding  # noqa: E402

from code_assistant import indexer, retrieval  # noqa: E402
from code_assistant.errors import IngestionError  # noqa: E402
from tests.test_tracking import _settings  # noqa: E402


@pytest.fixture
def repo(tmp_path: Path, monkeypatch) -> Path:
    monkeypatch.setattr(indexer, "get_embeddings", lambda _: DeterministicFakeEmbedding(size=8))
    root = tmp_path / "repo"
    root.mkdir()
    (root / "auth.py").write_text("def resolve_repo(path):\n    return path\n")
    (root / "panier.js").write_text("export function rafraichirPanier() {\n  return 1\n}\n")
    return root


def _doc(source: str, n: int) -> Document:
    return Document(page_content="", metadata={"source": source, "chunk_id": f"{source}{n}"})


def test_tokenize_splits_identifiers_and_drops_accents():
    assert retrieval.tokenize("Où sont les mots_de_passe résolus par resolveRepo ?") == [
        "mot", "passe", "resolu", "resolve", "repo"]


@pytest.mark.parametrize("mode", ["hybrid", "vector", "bm25"])
def test_modes_return_documents(repo, tmp_path, mode):
    settings = replace(_settings(tmp_path, enabled=False), retrieval_mode=mode)
    if mode != "bm25":
        indexer.ingest_repository(repo, settings)
    docs = retrieval.search(repo, "resolveRepo", settings)
    if mode != "vector":
        assert docs[0].metadata["source"] == "auth.py"
    assert {d.metadata["source"] for d in docs} <= {"auth.py", "panier.js"}


def test_fuse_rewards_agreement_and_limits_one_file():
    a, b, c = _doc("a", 1), _doc("b", 1), _doc("c", 1)
    assert retrieval.fuse([[a, b], [b, c]], k=3)[0] is b
    many = [_doc("gros", i) for i in range(10)] + [_doc("petit", 0)]
    assert [d.metadata["source"] for d in retrieval.fuse([many], k=8)] == ["gros"] * 3 + ["petit"]


def test_failed_ingestion_keeps_previous_index(repo, tmp_path):
    settings = _settings(tmp_path, enabled=False)
    indexer.ingest_repository(repo, settings)

    def fail(_path):
        raise OSError("disque plein")

    with pytest.raises(IngestionError):
        indexer.ingest_repository(repo, settings, on_file=fail)
    assert len(indexer.load_index(repo, settings).get()["ids"]) == 2


def test_reindexing_refreshes_bm25(repo, tmp_path):
    settings = _settings(tmp_path, enabled=False)
    indexer.ingest_repository(repo, settings)
    assert retrieval.search(repo, "resolve", settings)
    (repo / "facture.py").write_text("def calculer_facture():\n    pass\n")
    indexer.ingest_repository(repo, settings)
    assert retrieval.search(repo, "calculer facture", settings)[0].metadata["source"] == "facture.py"


def test_french_question_finds_english_code(repo, tmp_path):
    (repo / "security.py").write_text("def verify_password(user):\n    return user\n")
    settings = replace(_settings(tmp_path, enabled=False), retrieval_mode="bm25")
    docs = retrieval.search(repo, "Comment le mot de passe est-il vérifié ?", settings)
    assert docs[0].metadata["source"] == "security.py"


def test_tests_come_after_the_code_unless_asked():
    code, test = _doc("app.py", 1), _doc("tests/test_app.py", 1)
    assert retrieval.fuse([[test, code]], k=2, secondary_weight=0.7)[0] is code
    assert retrieval.fuse([[test, code]], k=2)[0] is test


def test_reranker_reorders_and_failure_is_harmless(monkeypatch, tmp_path):
    settings = replace(_settings(tmp_path, enabled=False), rerank_model="faux")
    docs = [_doc("a", 1), _doc("b", 1)]

    class Faux:
        def predict(self, pairs):
            return [0.1, 0.9]

    monkeypatch.setattr(retrieval, "_load_reranker", lambda _: Faux())
    assert retrieval.rerank("q", docs, settings) == docs[::-1]

    def absent(_):
        raise OSError("hors ligne")

    monkeypatch.setattr(retrieval, "_load_reranker", absent)
    assert retrieval.rerank("q", docs, settings) == docs

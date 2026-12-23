"""Découpage du code par langage et indexation dans Chroma."""
from __future__ import annotations

import hashlib
import logging
import threading
from collections.abc import Callable
from dataclasses import dataclass, replace
from itertools import chain
from pathlib import Path

from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from code_assistant.config import Settings
from code_assistant.errors import CodeAssistantError, IngestionError
from code_assistant.loader import SourceFile, is_env_file, iter_source_files
from code_assistant.providers import get_embeddings
from code_assistant.scanners.secrets import redact_text
from code_assistant.symbols import extract_symbols

logger = logging.getLogger(__name__)

ADD_BATCH_SIZE = 256
STAGING_SUFFIX = "_staging"
# Valable dans un seul processus : avec plusieurs workers uvicorn, prévoir un verrou partagé.
_INDEX_LOCK = threading.RLock()
_generation = 0  # change à chaque réindexation : les caches construits sur l'index s'invalident


@dataclass(frozen=True)
class IngestStats:
    files: int
    chunks: int
    collection: str


def collection_name_for(repo_root: Path, settings: Settings) -> str:
    # Modèle d'embedding et découpage font partie du nom : chaque configuration a son propre index
    # (pas de mélange de dimensions, comparaison de configurations possible dans MLflow).
    key = (f"{repo_root.resolve()}|{settings.embedding_provider}|{settings.embedding_model}"
           f"|{settings.chunk_size}|{settings.chunk_overlap}")
    return "repo_" + hashlib.sha1(key.encode(), usedforsecurity=False).hexdigest()[:20]


def _splitter_for(language: str | None, settings: Settings) -> RecursiveCharacterTextSplitter:
    kwargs = {"chunk_size": settings.chunk_size, "chunk_overlap": settings.chunk_overlap, "add_start_index": True}
    if language:
        try:
            return RecursiveCharacterTextSplitter.from_language(Language(language), **kwargs)
        except ValueError:
            logger.debug("Pas de splitter dédié pour %s", language)
    return RecursiveCharacterTextSplitter(**kwargs)


def split_source(source: SourceFile, settings: Settings) -> list[Document]:
    symbols = extract_symbols(source)
    # Masquage avant indexation : Chroma, le LLM et les traces MLflow ne voient jamais le secret.
    source = replace(source, content=redact_text(source.content, is_config=source.language is None))
    splitter = _splitter_for(source.language, settings)
    docs = splitter.create_documents(
        [source.content],
        metadatas=[{"source": source.rel_path, "language": source.language or "text"}],
    )

    for index, doc in enumerate(docs):
        start_index = doc.metadata.pop("start_index", -1)
        start_line = source.content.count("\n", 0, start_index) + 1 if start_index >= 0 else 1
        end_line = start_line + doc.page_content.count("\n")
        names = [s.name for s in symbols if s.start_line <= end_line and s.end_line >= start_line]
        doc.metadata.update({
            "start_line": start_line,
            "end_line": end_line,
            "symbols": ", ".join(names),
            "chunk_id": hashlib.sha1(f"{source.rel_path}::{index}".encode(), usedforsecurity=False).hexdigest(),
        })
        # En-tête dans le texte embarqué : améliore la recherche par nom de fichier/fonction.
        doc.page_content = f"# Fichier: {source.rel_path}\n# Symboles: {doc.metadata['symbols']}\n{doc.page_content}"
    return docs


def generation() -> int:
    return _generation


def open_vectorstore(repo_root: Path, settings: Settings, suffix: str = "") -> Chroma:
    try:
        settings.persist_dir.mkdir(parents=True, exist_ok=True)
        return Chroma(
            collection_name=collection_name_for(repo_root, settings) + suffix,
            embedding_function=get_embeddings(settings),
            persist_directory=str(settings.persist_dir),
            collection_metadata={"hnsw:space": "cosine"},
        )
    except OSError as exc:
        raise IngestionError(f"Dossier d'index inaccessible ({settings.persist_dir}) : {exc}") from exc


def _flush(store: Chroma, batch: list[Document]) -> int:
    if not batch:
        return 0
    store.add_documents(batch, ids=[d.metadata["chunk_id"] for d in batch])
    count = len(batch)
    batch.clear()
    return count


def ingest_repository(
    repo_root: Path, settings: Settings, on_file: Callable[[str], None] | None = None
) -> IngestStats:
    """Indexation en flux : au plus ADD_BATCH_SIZE chunks en mémoire, quelle que soit la taille du dépôt.

    L'index est construit à côté puis substitué à l'ancien : un échec laisse l'ancien intact.
    `on_file(chemin)` suit la progression ; une exception levée par ce rappel interrompt l'indexation.
    """
    global _generation
    sources = (
        s for s in iter_source_files(repo_root, settings.max_file_bytes, settings.exclude_patterns)
        if not is_env_file(s.path)  # scannés, mais jamais indexés
    )
    first = next(sources, None)
    if first is None:  # vérifié avant reset : un dossier vide n'efface pas l'index existant
        raise IngestionError(f"Aucun fichier source supporté dans {repo_root}")

    files = chunks = 0
    batch: list[Document] = []
    try:
        with _INDEX_LOCK:
            store = open_vectorstore(repo_root, settings, STAGING_SUFFIX)
            store.reset_collection()
            for source in chain([first], sources):
                files += 1
                if on_file:
                    on_file(source.rel_path)
                for doc in split_source(source, settings):
                    batch.append(doc)
                    if len(batch) >= ADD_BATCH_SIZE:
                        chunks += _flush(store, batch)
                        logger.info("Indexé %d chunks (%d fichiers)", chunks, files)
            chunks += _flush(store, batch)
            open_vectorstore(repo_root, settings).delete_collection()
            store._collection.modify(name=collection_name_for(repo_root, settings))
            _generation += 1
    except CodeAssistantError:
        raise
    except Exception as exc:
        raise IngestionError(f"Échec de l'indexation : {exc}") from exc

    return IngestStats(files=files, chunks=chunks, collection=collection_name_for(repo_root, settings))


def load_index(repo_root: Path, settings: Settings) -> Chroma:
    try:
        with _INDEX_LOCK:
            store = open_vectorstore(repo_root, settings)
            is_empty = not store.get(limit=1)["ids"]
    except CodeAssistantError:
        raise
    except Exception as exc:
        raise IngestionError(f"Index illisible : {exc}") from exc
    if is_empty:
        raise IngestionError(f"Dépôt non indexé. Lancez d'abord : python -m code_assistant ingest -r {repo_root}")
    return store


def delete_index(repo_root: Path, settings: Settings) -> None:
    with _INDEX_LOCK:
        open_vectorstore(repo_root, settings).delete_collection()

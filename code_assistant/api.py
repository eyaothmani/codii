"""API HTTP. Lancement : uvicorn code_assistant.api:app --reload"""
from __future__ import annotations

import logging
import secrets
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Security
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field

from code_assistant import chains, tracking
from code_assistant.config import get_settings
from code_assistant.errors import CodeAssistantError, ConfigError, IngestionError, LLMError
from code_assistant.indexer import ingest_repository
from code_assistant.scanners import scan_repository

logger = logging.getLogger(__name__)
app = FastAPI(title="Code Assistant RAG", version="1.0.0")

MIN_API_KEY_LENGTH = 32
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def require_api_key(provided: Annotated[str | None, Security(api_key_header)]) -> None:
    """Refuse tout appel si CODII_API_KEY est absente ou trop courte : jamais d'API ouverte par oubli."""
    expected = get_settings().api_key
    if len(expected) < MIN_API_KEY_LENGTH:
        logger.error("CODII_API_KEY absente ou < %d caractères : requête refusée.", MIN_API_KEY_LENGTH)
        raise HTTPException(status_code=503, detail="API non configurée.")
    if not secrets.compare_digest((provided or "").encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="Clé API absente ou invalide.")


router = APIRouter(dependencies=[Depends(require_api_key)])

ERROR_STATUS = {ConfigError: 500, IngestionError: 400, LLMError: 502}


class RepoRequest(BaseModel):
    repo_path: str = Field(min_length=1)


class QuestionRequest(RepoRequest):
    question: str = Field(min_length=3, max_length=4000)


class AuditRequest(RepoRequest):
    max_findings: int = Field(default=40, ge=1, le=200)


@app.exception_handler(CodeAssistantError)
async def handle_domain_error(_: Request, exc: CodeAssistantError) -> JSONResponse:
    status = next((code for cls, code in ERROR_STATUS.items() if isinstance(exc, cls)), 500)
    if status >= 500:
        logger.error("Erreur %s : %s", type(exc).__name__, exc)
    return JSONResponse(status_code=status, content={"error": type(exc).__name__, "detail": str(exc)})


def resolve_repo(raw_path: str) -> Path:
    """Empêche l'accès à des dossiers hors ALLOWED_ROOT (path traversal)."""
    allowed_root = get_settings().allowed_root
    path = Path(raw_path).expanduser()
    path = (path if path.is_absolute() else allowed_root / path).resolve()
    if not path.is_relative_to(allowed_root):
        raise HTTPException(status_code=403, detail="Dépôt hors de ALLOWED_ROOT.")
    if not path.is_dir():
        raise HTTPException(status_code=404, detail=f"Dossier introuvable : {raw_path}")
    return path


# Endpoints synchrones : FastAPI les exécute dans un thread pool (appels LLM/embeddings bloquants).
@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@router.post("/ingest")
def ingest(req: RepoRequest) -> dict:
    repo, settings = resolve_repo(req.repo_path), get_settings()
    with tracking.run("api.ingest", settings, {"repo": repo.name}) as run:
        stats = ingest_repository(repo, settings)
        run.log_metrics({"files": stats.files, "chunks": stats.chunks})
    return {"files": stats.files, "chunks": stats.chunks, "collection": stats.collection}


@router.post("/ask")
def ask(req: QuestionRequest) -> dict:
    repo, settings = resolve_repo(req.repo_path), get_settings()
    with tracking.run("api.ask", settings, {"repo": repo.name}, prompt="qa") as run:
        answer = chains.ask(repo, req.question, settings)
        tracking.log_answer(run, req.question, answer.text, answer.sources)
    return {"answer": answer.text, "sources": answer.sources}


@router.post("/explain")
def explain(req: QuestionRequest) -> dict:
    repo, settings = resolve_repo(req.repo_path), get_settings()
    with tracking.run("api.explain", settings, {"repo": repo.name}, prompt="explain") as run:
        answer = chains.explain_feature(repo, req.question, settings)
        tracking.log_answer(run, req.question, answer.text, answer.sources)
    return {"answer": answer.text, "sources": answer.sources}


@router.post("/overview")
def overview(req: RepoRequest) -> dict:
    repo, settings = resolve_repo(req.repo_path), get_settings()
    with tracking.run("api.overview", settings, {"repo": repo.name}, prompt="overview") as run:
        answer = chains.overview(repo, settings)
        run.log_text(answer.text, "overview.md")
    return {"answer": answer.text}


@router.post("/scan")
def scan(req: RepoRequest) -> dict:
    repo, settings = resolve_repo(req.repo_path), get_settings()
    with tracking.run("api.scan", settings, {"repo": repo.name}) as run:
        findings = scan_repository(repo, settings.max_file_bytes)
        tracking.log_findings(run, findings)
    return {"count": len(findings), "findings": [f.to_dict() for f in findings]}


@router.post("/audit")
def audit(req: AuditRequest) -> dict:
    repo, settings = resolve_repo(req.repo_path), get_settings()
    with tracking.run("api.audit", settings, {"repo": repo.name}, prompt="audit") as run:
        answer, findings = chains.audit(repo, settings, req.max_findings)
        tracking.log_findings(run, findings)
        run.log_text(answer.text, "audit.md")
    return {"report": answer.text, "count": len(findings), "findings": [f.to_dict() for f in findings]}


app.include_router(router)

if get_settings().web_enabled:
    from code_assistant.web.routes import installer

    installer(app, get_settings(), Path(__file__).resolve().parents[1] / "frontend" / "dist")

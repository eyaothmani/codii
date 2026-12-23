"""Chaînes LangChain : Q&R sourcée, explication de fonctionnalité, vue d'ensemble, audit de fuites."""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

from langchain_core.documents import Document
from langchain_core.messages import AIMessage
from langchain_core.prompts import ChatPromptTemplate

from code_assistant import prompts
from code_assistant.config import Settings
from code_assistant.errors import LLMError
from code_assistant.loader import iter_source_files, language_for
from code_assistant.providers import get_llm
from code_assistant.retrieval import search
from code_assistant.scanners import Finding, scan_repository
from code_assistant.scanners.secrets import redact_line, redact_text
from code_assistant.symbols import build_repo_map

logger = logging.getLogger(__name__)

AUDIT_CONTEXT_LINES = 6

@dataclass(frozen=True)
class Answer:
    text: str
    sources: list[str]


def raw_text(message: AIMessage) -> str:
    text = message.text  # propriété dans langchain-core 1.x, méthode en 0.3
    return (text if isinstance(text, str) else text()) or ""


def _message_text(message: AIMessage) -> str:
    metadata = message.response_metadata or {}
    stop_reason = metadata.get("stop_reason") or metadata.get("done_reason")
    if stop_reason == "refusal":
        raise LLMError("Le modèle a refusé la requête (stop_reason=refusal).")

    text = raw_text(message)
    if not text.strip():
        raise LLMError("Réponse vide du modèle.")
    if stop_reason in {"max_tokens", "length"}:
        text += "\n\n> ⚠️ Réponse tronquée : limite de tokens atteinte."
    return text


def _describe_provider_error(exc: Exception) -> str:
    try:
        import anthropic
    except ImportError:
        return f"Erreur du fournisseur LLM : {exc}"

    if isinstance(exc, anthropic.AuthenticationError):
        return "Clé API Anthropic invalide ou absente (ANTHROPIC_API_KEY)."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "Accès refusé à ce modèle pour cette clé API."
    if isinstance(exc, anthropic.NotFoundError):
        return "Modèle introuvable : vérifiez LLM_MODEL."
    if isinstance(exc, anthropic.RateLimitError):
        return "Quota / limite de débit atteint. Réessayez plus tard."
    if isinstance(exc, anthropic.BadRequestError):
        return f"Requête invalide (contexte trop long ?) : {exc.message}"
    if isinstance(exc, anthropic.APIStatusError):
        return f"Erreur API Anthropic {exc.status_code} : {exc.message}"
    if isinstance(exc, anthropic.APIConnectionError):
        return "Connexion à l'API Anthropic impossible (réseau / proxy)."
    return f"Erreur du fournisseur LLM : {exc}"


def _run(prompt: ChatPromptTemplate, settings: Settings, **inputs: str) -> str:
    chain = prompt | get_llm(settings)
    try:
        message = chain.invoke(inputs)
    except Exception as exc:
        raise LLMError(_describe_provider_error(exc)) from exc
    return _message_text(message)


def _format_docs(docs: list[Document]) -> str:
    blocks = []
    for doc in docs:
        meta = doc.metadata
        ref = f"{meta.get('source')}:{meta.get('start_line')}-{meta.get('end_line')}"
        blocks.append(f"### {ref}\n```{meta.get('language', '')}\n{doc.page_content}\n```")
    return "\n\n".join(blocks)


def _retrieve(repo_root: Path, query: str, settings: Settings) -> list[Document]:
    docs = search(repo_root, query, settings)
    if not docs:
        raise LLMError("Aucun extrait pertinent trouvé dans l'index.")
    return docs


def _sources(docs: list[Document]) -> list[str]:
    seen = dict.fromkeys(
        f"{d.metadata.get('source')}:{d.metadata.get('start_line')}-{d.metadata.get('end_line')}" for d in docs
    )
    return list(seen)


def ask_with_context(repo_root: Path, question: str, settings: Settings) -> tuple[Answer, str]:
    """Réponse + extraits exacts donnés au LLM (nécessaires au juge)."""
    docs = _retrieve(repo_root, question, settings)
    context = _format_docs(docs)
    text = _run(prompts.template("qa"), settings, context=context, question=question)
    return Answer(text, _sources(docs)), context


def ask(repo_root: Path, question: str, settings: Settings) -> Answer:
    return ask_with_context(repo_root, question, settings)[0]


def judge_raw(context: str, question: str, answer: str, settings: Settings) -> str:
    return _run(prompts.template("judge"), settings, context=context, question=question, answer=answer)


def explain_feature(repo_root: Path, feature: str, settings: Settings) -> Answer:
    docs = _retrieve(repo_root, feature, settings)
    text = _run(prompts.template("explain"), settings, context=_format_docs(docs), question=feature)
    return Answer(text, _sources(docs))


def overview(repo_root: Path, settings: Settings, max_chars: int = 60_000) -> Answer:
    repo_map, truncated = build_repo_map(
        iter_source_files(repo_root, settings.max_file_bytes, settings.exclude_patterns), max_chars
    )
    if not repo_map:
        raise LLMError("Aucun fichier source à analyser.")
    if truncated:
        logger.warning("Carte du dépôt tronquée à %d caractères.", max_chars)
    note = f" (TRONQUÉE à {max_chars} caractères, dépôt partiel)" if truncated else ""
    text = _run(prompts.template("overview"), settings, repo_map=repo_map, truncated_note=note)
    return Answer(text, [])


def _finding_with_context(finding: Finding, repo_root: Path) -> str:
    path = repo_root / finding.file
    try:
        raw = "\n".join(path.read_text(encoding="utf-8", errors="replace").splitlines())
        # Ne jamais envoyer un secret en clair au LLM. Fichier entier : une clé PEM tient sur plusieurs lignes.
        lines = redact_text(raw, is_config=language_for(path) is None).split("\n")
    except OSError:
        lines = []
    start = max(finding.line - AUDIT_CONTEXT_LINES, 1)
    end = min(finding.line + AUDIT_CONTEXT_LINES, len(lines))
    excerpt = (
        "\n".join(f"{n:>5} | {lines[n - 1]}" for n in range(start, end + 1))
        if lines else redact_line(finding.snippet)
    )
    return (
        f"### [{finding.severity.upper()}] {finding.rule_id} — {finding.file}:{finding.line}\n"
        f"{finding.message}\n```\n{excerpt}\n```"
    )


def audit(repo_root: Path, settings: Settings, max_findings: int = 40) -> tuple[Answer, list[Finding]]:
    findings = scan_repository(repo_root, settings.max_file_bytes)
    if not findings:
        return Answer("Aucune alerte détectée par l'analyse statique.", []), []

    selected = findings[:max_findings]  # déjà triées par sévérité
    note = f" ({len(selected)} sur {len(findings)}, les plus sévères)" if len(findings) > max_findings else ""
    blocks = "\n\n".join(_finding_with_context(f, repo_root) for f in selected)
    text = _run(prompts.template("audit"), settings, findings=blocks, truncated_note=note)
    return Answer(text, [f"{f.file}:{f.line}" for f in selected]), findings

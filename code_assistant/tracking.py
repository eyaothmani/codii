"""Suivi des runs dans MLflow (activé par MLFLOW_ENABLED=true).

Le suivi ne doit jamais casser une commande : toute erreur MLflow est journalisée puis ignorée.
"""
from __future__ import annotations

import logging
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from typing import Any

from code_assistant.config import Settings

logger = logging.getLogger(__name__)

MAX_PARAM_LENGTH = 500
_configured_for: tuple[str, str] | None = None


class Run:
    """Façade MLflow : no-op si le suivi est désactivé ou indisponible."""

    def __init__(self, mlflow_module: Any | None = None) -> None:
        self._mlflow = mlflow_module

    @property
    def active(self) -> bool:
        return self._mlflow is not None

    def _safe(self, method: str, *args: Any, **kwargs: Any) -> None:
        if self._mlflow is None:
            return
        try:
            getattr(self._mlflow, method)(*args, **kwargs)
        except Exception as exc:
            logger.warning("MLflow.%s ignoré : %s", method, exc)

    def log_params(self, params: dict[str, Any]) -> None:
        self._safe("log_params", {k: str(v)[:MAX_PARAM_LENGTH] for k, v in params.items()})

    def log_metrics(self, metrics: dict[str, float]) -> None:
        self._safe("log_metrics", {k: float(v) for k, v in metrics.items()})

    def set_tags(self, tags: dict[str, Any]) -> None:
        self._safe("set_tags", {k: str(v)[:MAX_PARAM_LENGTH] for k, v in tags.items()})

    def log_text(self, text: str, artifact_file: str) -> None:
        self._safe("log_text", text, artifact_file)

    def log_dict(self, data: Any, artifact_file: str) -> None:
        self._safe("log_dict", data, artifact_file)


def settings_params(settings: Settings) -> dict[str, Any]:
    return {
        "llm_provider": settings.llm_provider,
        "llm_model": settings.llm_model,
        "embedding_provider": settings.embedding_provider,
        "embedding_model": settings.embedding_model,
        "chunk_size": settings.chunk_size,
        "chunk_overlap": settings.chunk_overlap,
        "top_k": settings.top_k,
        "retrieval_mode": settings.retrieval_mode,
        "rerank_model": settings.rerank_model or "aucun",
    }


def findings_metrics(findings: Iterable[Any]) -> dict[str, float]:
    findings = list(findings)
    metrics: dict[str, float] = {"findings_total": len(findings)}
    metrics.update({f"severity_{k}": v for k, v in Counter(f.severity for f in findings).items()})
    metrics.update({f"category_{k}": v for k, v in Counter(f.category for f in findings).items()})
    return metrics


def log_answer(run: Run, question: str, text: str, sources: list[str]) -> None:
    run.log_metrics({"num_sources": len(sources), "answer_chars": len(text)})
    sources_md = "\n".join(f"- {s}" for s in sources) or "_aucune_"
    run.log_text(f"## Question\n\n{question}\n\n## Réponse\n\n{text}\n\n## Sources\n\n{sources_md}\n", "answer.md")


def log_findings(run: Run, findings: list[Any]) -> None:
    run.log_metrics(findings_metrics(findings))
    run.log_dict([f.to_dict() for f in findings], "findings.json")


def configure_mlflow(settings: Settings) -> Any | None:
    global _configured_for
    if not settings.mlflow_enabled:
        return None
    try:
        import mlflow
    except ImportError:
        logger.warning("MLFLOW_ENABLED=true mais MLflow n'est pas installé : pip install mlflow")
        return None

    target = (settings.mlflow_tracking_uri, settings.mlflow_experiment)
    if _configured_for != target:
        try:
            mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
            mlflow.set_experiment(settings.mlflow_experiment)
        except Exception as exc:
            logger.warning("Initialisation MLflow impossible (%s) : %s", settings.mlflow_tracking_uri, exc)
            return None
        if settings.mlflow_langchain_autolog:
            try:
                import mlflow.langchain

                mlflow.langchain.autolog()
            except Exception as exc:  # version de LangChain non supportée, extra manquant…
                logger.warning("Autolog LangChain indisponible : %s", exc)
        _configured_for = target
    return mlflow


@contextmanager
def run(
    name: str,
    settings: Settings,
    tags: dict[str, Any] | None = None,
    nested: bool = False,
    prompt: str | None = None,
) -> Iterator[Run]:
    """Ouvre un run MLflow : paramètres de config, durée et statut sont journalisés automatiquement."""
    mlflow = configure_mlflow(settings)
    if mlflow is not None:
        try:
            mlflow.start_run(run_name=name, nested=nested)
        except Exception as exc:
            logger.warning("Démarrage du run MLflow impossible : %s", exc)
            mlflow = None

    tracker = Run(mlflow)
    if mlflow is None:
        yield tracker
        return

    tracker.set_tags({"command": name, **(tags or {})})
    tracker.log_params(settings_params(settings))
    if prompt:
        from code_assistant.prompts import version

        tracker.log_params({"prompt_name": prompt, "prompt_version": version(prompt)})
    start = time.perf_counter()
    status = "FINISHED"
    try:
        yield tracker
    except BaseException as exc:
        status = "KILLED" if isinstance(exc, KeyboardInterrupt) else "FAILED"
        tracker.set_tags({"error": f"{type(exc).__name__}: {exc}"})
        raise
    finally:
        tracker.log_metrics({"duration_s": time.perf_counter() - start})
        try:
            mlflow.end_run(status=status)
        except Exception as exc:
            logger.warning("Clôture du run MLflow impossible : %s", exc)

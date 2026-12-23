from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

from code_assistant.errors import ConfigError

LLM_PROVIDERS = {"anthropic", "gemini", "ollama"}
DEFAULT_MODELS = {"anthropic": "claude-opus-5-5", "gemini": "gemini-3.5-flash-lite", "ollama": "qwen2.5-coder:7b"}
EMBEDDING_PROVIDERS = {"huggingface", "ollama"}
# hybrid : BM25 + vecteurs fusionnés ; bm25 : mots seulement, sans modèle ni index à construire.
RETRIEVAL_MODES = {"hybrid", "vector", "bm25"}


@dataclass(frozen=True)
class Settings:
    llm_provider: str
    llm_model: str
    embedding_provider: str
    embedding_model: str
    persist_dir: Path
    chunk_size: int
    chunk_overlap: int
    top_k: int
    max_file_bytes: int
    allowed_root: Path
    mlflow_enabled: bool = False
    mlflow_tracking_uri: str = "sqlite:///mlflow.db"
    mlflow_experiment: str = "code-assistant"
    mlflow_langchain_autolog: bool = True
    embedding_batch_size: int = 16
    exclude_patterns: tuple[str, ...] = ()
    api_key: str = field(default="", repr=False)
    retrieval_mode: str = "hybrid"
    rerank_model: str = ""
    llm_max_per_minute: int = 0  # 0 : sans limite
    web_enabled: bool = False
    data_dir: Path = Path(".codii")
    web_max_files: int = 1500
    web_max_mb: int = 60
    web_clone_timeout_s: int = 120
    web_max_repos: int = 20
    web_analyses_per_hour: int = 10
    web_llm_calls_per_hour: int = 60
    web_llm_calls_per_day: int = 300


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    value = raw.strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off", ""}:
        return False
    raise ConfigError(f"{name} doit être un booléen (reçu : {raw!r}).")


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = os.getenv(name, str(default))
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} doit être un entier (reçu : {raw!r}).") from exc
    if value < minimum:
        raise ConfigError(f"{name} doit être >= {minimum} (reçu : {value}).")
    return value


def _choice_env(name: str, default: str, allowed: set[str]) -> str:
    value = os.getenv(name, default).strip().lower()
    if value not in allowed:
        raise ConfigError(f"{name} doit valoir {sorted(allowed)} (reçu : {value!r}).")
    return value


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    load_dotenv()
    llm_provider = _choice_env("LLM_PROVIDER", "anthropic", LLM_PROVIDERS)
    settings = Settings(
        llm_provider=llm_provider,
        llm_model=os.getenv("LLM_MODEL", "").strip() or DEFAULT_MODELS[llm_provider],
        # L'offre gratuite de Gemini refuse les appels trop rapprochés : on patiente plutôt que d'échouer.
        llm_max_per_minute=_int_env("LLM_MAX_PER_MINUTE", 12 if llm_provider == "gemini" else 0, minimum=0),
        embedding_provider=_choice_env("EMBEDDING_PROVIDER", "huggingface", EMBEDDING_PROVIDERS),
        embedding_model=os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3"),
        persist_dir=Path(os.getenv("CHROMA_DIR", ".chroma")).resolve(),
        chunk_size=_int_env("CHUNK_SIZE", 1500, minimum=200),
        chunk_overlap=_int_env("CHUNK_OVERLAP", 200, minimum=0),
        top_k=_int_env("TOP_K", 8),
        max_file_bytes=_int_env("MAX_FILE_BYTES", 500_000),
        allowed_root=Path(os.getenv("ALLOWED_ROOT", ".")).resolve(),
        mlflow_enabled=_bool_env("MLFLOW_ENABLED", False),
        mlflow_tracking_uri=os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db"),
        mlflow_experiment=os.getenv("MLFLOW_EXPERIMENT", "code-assistant"),
        mlflow_langchain_autolog=_bool_env("MLFLOW_LANGCHAIN_AUTOLOG", True),
        embedding_batch_size=_int_env("EMBEDDING_BATCH_SIZE", 16),
        exclude_patterns=tuple(p.strip() for p in os.getenv("EXCLUDE_PATTERNS", "").split(",") if p.strip()),
        api_key=os.getenv("CODII_API_KEY", "").strip(),
        retrieval_mode=_choice_env("RETRIEVAL_MODE", "hybrid", RETRIEVAL_MODES),
        rerank_model=os.getenv("RERANK_MODEL", "").strip(),
        web_enabled=_bool_env("WEB_ENABLED", False),
        data_dir=Path(os.getenv("CODII_DATA_DIR", ".codii")).resolve(),
        web_max_files=_int_env("WEB_MAX_FILES", 1500),
        web_max_mb=_int_env("WEB_MAX_MB", 60),
        web_clone_timeout_s=_int_env("WEB_CLONE_TIMEOUT_S", 120),
        web_max_repos=_int_env("WEB_MAX_REPOS", 20),
        web_analyses_per_hour=_int_env("WEB_ANALYSES_PER_HOUR", 10),
        web_llm_calls_per_hour=_int_env("WEB_LLM_CALLS_PER_HOUR", 60),
        web_llm_calls_per_day=_int_env("WEB_LLM_CALLS_PER_DAY", 300),
    )
    if settings.chunk_overlap >= settings.chunk_size:
        raise ConfigError("CHUNK_OVERLAP doit être inférieur à CHUNK_SIZE.")
    return settings

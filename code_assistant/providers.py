"""Fabriques LLM / embeddings. Imports paresseux : seul le provider choisi doit être installé."""
from __future__ import annotations

import os
from functools import lru_cache

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel
from langchain_core.rate_limiters import InMemoryRateLimiter

from code_assistant.config import Settings
from code_assistant.errors import ConfigError

MAX_OUTPUT_TOKENS = 16_000
REQUEST_TIMEOUT_S = 300
API_KEYS = {"anthropic": "ANTHROPIC_API_KEY", "gemini": "GEMINI_API_KEY"}
LLM_PACKAGES = {
    "anthropic": "langchain-anthropic", "gemini": "langchain-google-genai", "ollama": "langchain-ollama",
}


def _missing(package: str) -> ConfigError:
    return ConfigError(f"Package manquant : `pip install {package}`")


def llm_available(settings: Settings) -> bool:
    """Ollama n'a pas de clé ; pour les autres, sans clé, inutile de tenter un appel."""
    variable = API_KEYS.get(settings.llm_provider)
    return variable is None or bool(os.getenv(variable, "").strip())


@lru_cache(maxsize=4)
def _rate_limiter(per_minute: int) -> InMemoryRateLimiter:
    """Partagé par tous les appels du processus, avec une petite réserve pour démarrer vite."""
    return InMemoryRateLimiter(requests_per_second=per_minute / 60, check_every_n_seconds=0.1, max_bucket_size=3)


def get_llm(settings: Settings, max_tokens: int = MAX_OUTPUT_TOKENS) -> BaseChatModel:
    limiter = _rate_limiter(settings.llm_max_per_minute) if settings.llm_max_per_minute else None
    try:
        if settings.llm_provider == "gemini":
            from langchain_google_genai import ChatGoogleGenerativeAI

            if not llm_available(settings):
                raise ConfigError("GEMINI_API_KEY est absente du fichier .env.")
            return ChatGoogleGenerativeAI(
                model=settings.llm_model,
                google_api_key=os.environ["GEMINI_API_KEY"].strip(),
                max_output_tokens=max_tokens,
                timeout=REQUEST_TIMEOUT_S,
                max_retries=4,
                rate_limiter=limiter,
            )
        if settings.llm_provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=settings.llm_model,
                max_tokens=max_tokens,
                timeout=REQUEST_TIMEOUT_S,
                max_retries=3,
                rate_limiter=limiter,
            )
        from langchain_ollama import ChatOllama

        return ChatOllama(model=settings.llm_model, temperature=0, num_ctx=32_768)
    except ImportError as exc:
        raise _missing(LLM_PACKAGES[settings.llm_provider]) from exc
    except ConfigError:
        raise
    except Exception as exc:  # validation pydantic : clé absente, modèle invalide…
        raise ConfigError(f"Initialisation du LLM impossible : {exc}") from exc


def get_embeddings(settings: Settings) -> Embeddings:
    return _load_embeddings(settings.embedding_provider, settings.embedding_model, settings.embedding_batch_size)


@lru_cache(maxsize=2)
def _load_embeddings(provider: str, model: str, batch_size: int) -> Embeddings:
    """Un modèle d'embedding pèse de 100 Mo à 2 Go en RAM : il est chargé une fois par processus, pas par appel."""
    try:
        if provider == "huggingface":
            from langchain_huggingface import HuggingFaceEmbeddings

            return HuggingFaceEmbeddings(
                model_name=model,
                model_kwargs={"device": "cpu"},
                # Petits lots : pic mémoire maîtrisé pendant l'indexation.
                encode_kwargs={"normalize_embeddings": True, "batch_size": batch_size},
            )
        from langchain_ollama import OllamaEmbeddings

        return OllamaEmbeddings(model=model)
    except ImportError as exc:
        pkg = "langchain-huggingface sentence-transformers" if provider == "huggingface" else "langchain-ollama"
        raise _missing(pkg) from exc
    except Exception as exc:  # modèle introuvable, téléchargement échoué…
        raise ConfigError(f"Chargement des embeddings impossible ({model}) : {exc}") from exc

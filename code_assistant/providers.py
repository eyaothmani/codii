"""Fabriques LLM / embeddings. Imports paresseux : seul le provider choisi doit être installé."""
from __future__ import annotations

import os
from functools import lru_cache

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from code_assistant.config import Settings
from code_assistant.errors import ConfigError

MAX_OUTPUT_TOKENS = 16_000
REQUEST_TIMEOUT_S = 300


def _missing(package: str) -> ConfigError:
    return ConfigError(f"Package manquant : `pip install {package}`")


def llm_available(settings: Settings) -> bool:
    """Ollama n'a pas de clé ; pour Anthropic, sans clé, inutile de tenter un appel."""
    return settings.llm_provider != "anthropic" or bool(os.getenv("ANTHROPIC_API_KEY", "").strip())


def get_llm(settings: Settings, max_tokens: int = MAX_OUTPUT_TOKENS) -> BaseChatModel:
    try:
        if settings.llm_provider == "anthropic":
            from langchain_anthropic import ChatAnthropic

            return ChatAnthropic(
                model=settings.llm_model,
                max_tokens=max_tokens,
                timeout=REQUEST_TIMEOUT_S,
                max_retries=3,
            )
        from langchain_ollama import ChatOllama

        return ChatOllama(model=settings.llm_model, temperature=0, num_ctx=32_768)
    except ImportError as exc:
        pkg = "langchain-anthropic" if settings.llm_provider == "anthropic" else "langchain-ollama"
        raise _missing(pkg) from exc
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

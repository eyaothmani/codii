from dataclasses import replace

import pytest

pytest.importorskip("langchain_core")

from code_assistant import providers  # noqa: E402
from code_assistant.config import get_settings  # noqa: E402
from code_assistant.errors import ConfigError  # noqa: E402
from tests.test_tracking import _settings  # noqa: E402


@pytest.mark.parametrize("fournisseur, variable", [("gemini", "GEMINI_API_KEY"), ("anthropic", "ANTHROPIC_API_KEY")])
def test_model_is_available_only_with_its_key(tmp_path, monkeypatch, fournisseur, variable):
    settings = replace(_settings(tmp_path, enabled=False), llm_provider=fournisseur)
    monkeypatch.delenv(variable, raising=False)
    assert not providers.llm_available(settings)
    monkeypatch.setenv(variable, "cle")
    assert providers.llm_available(settings)


def test_gemini_defaults_and_missing_key(monkeypatch):
    monkeypatch.setattr("code_assistant.config.load_dotenv", lambda: None)
    for nom in ("LLM_MODEL", "LLM_MAX_PER_MINUTE", "GEMINI_API_KEY"):
        monkeypatch.delenv(nom, raising=False)
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    get_settings.cache_clear()
    try:
        settings = get_settings()
    finally:
        get_settings.cache_clear()
    assert settings.llm_model.startswith("gemini-") and settings.llm_max_per_minute == 12
    pytest.importorskip("langchain_google_genai")
    with pytest.raises(ConfigError, match="GEMINI_API_KEY"):
        providers.get_llm(settings)
    monkeypatch.setenv("GEMINI_API_KEY", "cle")
    assert settings.llm_model in providers.get_llm(settings).model

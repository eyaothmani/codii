from pathlib import Path

import pytest

from code_assistant import prompts
from tests.test_tracking import _settings


def test_version_is_stable_and_content_sensitive(monkeypatch):
    v1 = prompts.version("qa")
    assert v1 == prompts.version("qa") and len(v1) == 12
    changed = {**prompts.PROMPT_MESSAGES, "qa": [("system", "autre"), ("human", "{question}")]}
    monkeypatch.setattr(prompts, "PROMPT_MESSAGES", changed)
    assert prompts.version("qa") != v1


def test_to_mlflow_template_converts_variables_and_literals():
    converted = prompts.to_mlflow_template('Q : {question} -> {{"score": 1}}')
    assert converted == 'Q : {{question}} -> {"score": 1}'


def test_every_prompt_has_system_and_human():
    for name, messages in prompts.PROMPT_MESSAGES.items():
        assert [role for role, _ in messages] == ["system", "human"], name


def test_register_all_creates_then_skips_unchanged(tmp_path: Path):
    pytest.importorskip("mlflow")
    settings = _settings(tmp_path, enabled=True)
    first = prompts.register_all(settings)
    assert all(status.startswith("nouvelle version v1") for status in first.values()), first
    second = prompts.register_all(settings)
    assert all(status.startswith("inchangé") for status in second.values()), second

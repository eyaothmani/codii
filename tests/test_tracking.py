from dataclasses import replace
from pathlib import Path

import pytest

from code_assistant import tracking
from code_assistant.config import Settings
from code_assistant.scanners.models import Finding


def _settings(tmp_path: Path, enabled: bool) -> Settings:
    return Settings(
        llm_provider="anthropic", llm_model="claude-opus-5-5",
        embedding_provider="huggingface", embedding_model="BAAI/bge-m3",
        persist_dir=tmp_path / ".chroma", chunk_size=1500, chunk_overlap=200, top_k=8,
        max_file_bytes=500_000, allowed_root=tmp_path,
        mlflow_enabled=enabled, mlflow_tracking_uri=f"sqlite:///{(tmp_path / 'mlflow.db').as_posix()}",
        mlflow_experiment="test", mlflow_langchain_autolog=False,
    )


def test_disabled_tracking_is_noop(tmp_path: Path):
    with tracking.run("ask", _settings(tmp_path, enabled=False)) as run:
        assert not run.active
        run.log_metrics({"x": 1})  # ne lève rien


def test_findings_metrics_counts():
    findings = [
        Finding("a", "secret", "high", "f.py", 1, "", ""),
        Finding("b", "memory_leak", "low", "f.py", 2, "", ""),
        Finding("c", "secret", "high", "g.py", 3, "", ""),
    ]
    metrics = tracking.findings_metrics(findings)
    assert metrics == {"findings_total": 3, "severity_high": 2, "severity_low": 1,
                       "category_secret": 2, "category_memory_leak": 1}


def test_enabled_tracking_logs_run(tmp_path: Path):
    mlflow = pytest.importorskip("mlflow")
    settings = _settings(tmp_path, enabled=True)

    with tracking.run("ingest", settings, tags={"repo": "demo"}) as run:
        assert run.active
        run.log_metrics({"chunks": 42})

    runs = mlflow.search_runs(experiment_names=["test"])
    assert len(runs) == 1
    row = runs.iloc[0]
    assert row["metrics.chunks"] == 42
    assert row["params.chunk_size"] == "1500"
    assert row["tags.command"] == "ingest"
    assert row["status"] == "FINISHED"


def test_failed_command_marks_run_failed(tmp_path: Path):
    mlflow = pytest.importorskip("mlflow")
    settings = replace(_settings(tmp_path, enabled=True), mlflow_experiment="test-fail")

    with pytest.raises(ValueError), tracking.run("ask", settings):
        raise ValueError("boom")

    row = mlflow.search_runs(experiment_names=["test-fail"]).iloc[0]
    assert row["status"] == "FAILED"
    assert "boom" in row["tags.error"]

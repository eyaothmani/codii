import json
from pathlib import Path

import pytest

from code_assistant.errors import EvaluationError
from code_assistant.evaluation import EvalCase, aggregate, load_cases, score_case


def test_score_case_rank_and_recall():
    case = EvalCase("q", ("src/auth.py", "src/db"))
    row = score_case(case, ["src/api.py", "src/auth.py", "src/auth.py", "src/db/pool.py"])
    assert row["hit"] is True
    assert row["reciprocal_rank"] == 0.5  # doublon ignoré : auth.py au rang 2
    assert row["recall"] == 1.0


def test_score_case_miss():
    row = score_case(EvalCase("q", ("src/auth.py",)), ["src/api.py"])
    assert row["hit"] is False and row["reciprocal_rank"] == 0.0 and row["recall"] == 0.0


def test_directory_prefix_does_not_match_similar_name():
    row = score_case(EvalCase("q", ("src/db",)), ["src/db_utils.py"])
    assert row["hit"] is False


def test_aggregate():
    rows = [
        {"hit": True, "reciprocal_rank": 1.0, "recall": 1.0, "latency_s": 0.2},
        {"hit": False, "reciprocal_rank": 0.0, "recall": 0.0, "latency_s": 0.4},
    ]
    metrics = aggregate(rows)
    assert metrics["hit_rate"] == 0.5 and metrics["mrr"] == 0.5
    assert metrics["latency_avg_s"] == pytest.approx(0.3)


def test_load_cases_validation(tmp_path: Path):
    path = tmp_path / "cases.json"
    path.write_text(json.dumps([{"question": "Où ?", "expected_sources": ["a.py"]}]), encoding="utf-8")
    assert load_cases(path) == [EvalCase("Où ?", ("a.py",))]

    path.write_text(json.dumps([{"question": "Où ?", "expected_sources": []}]), encoding="utf-8")
    with pytest.raises(EvaluationError, match="expected_sources"):
        load_cases(path)

    path.write_text("{invalide", encoding="utf-8")
    with pytest.raises(EvaluationError, match="JSON invalide"):
        load_cases(path)


def test_bundled_dataset_is_valid():
    root = Path(__file__).resolve().parents[1]
    cases = load_cases(root / "eval" / "questions.json")
    for case in cases:
        for expected in case.expected_sources:
            assert (root / expected).exists(), expected

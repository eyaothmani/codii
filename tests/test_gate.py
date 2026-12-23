import pytest

from code_assistant.errors import EvaluationError
from code_assistant.evaluation import check_gate, parse_judgement


def test_parse_judgement_extracts_json_from_text():
    verdict = parse_judgement('Voici : {"faithfulness": 5, "relevance": 4, "justification": "OK"} fin')
    assert (verdict.faithfulness, verdict.relevance, verdict.justification) == (5, 4, "OK")


@pytest.mark.parametrize("raw, message", [
    ("pas de json", "sans objet JSON"),
    ('{"faithfulness": 5, "relevance": }', "JSON du juge invalide"),
    ('{"faithfulness": 7, "relevance": 4}', "faithfulness"),
    ('{"faithfulness": true, "relevance": 4}', "faithfulness"),
    ('{"faithfulness": 4}', "relevance"),
])
def test_parse_judgement_rejects_invalid(raw, message):
    with pytest.raises(EvaluationError, match=message):
        parse_judgement(raw)


def test_gate_passes_and_fails():
    metrics = {"hit_rate": 0.9, "mrr": 0.55}
    assert check_gate(metrics, {"hit_rate": 0.8, "mrr": None}) == []
    failures = check_gate(metrics, {"hit_rate": 0.8, "mrr": 0.6, "faithfulness_avg": 4.0})
    assert failures == ["mrr = 0.550 < 0.6", "faithfulness_avg : métrique absente (seuil 4.0)"]

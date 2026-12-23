"""Évaluation du RAG.

- Retrieval (sans LLM) : hit_rate@k, MRR (rang du premier fichier pertinent), recall.
- Génération (juge LLM, optionnel) : fidélité aux extraits et pertinence, notées de 1 à 5.
- Quality gate : seuils minimaux, utilisés par la CI pour bloquer une régression.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from code_assistant.config import Settings
from code_assistant.errors import EvaluationError


@dataclass(frozen=True)
class EvalCase:
    question: str
    expected_sources: tuple[str, ...]


@dataclass(frozen=True)
class EvalReport:
    metrics: dict[str, float]
    rows: list[dict]


def load_cases(path: Path) -> list[EvalCase]:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise EvaluationError(f"Jeu d'évaluation illisible : {path} ({exc})") from exc
    except json.JSONDecodeError as exc:
        raise EvaluationError(f"JSON invalide dans {path} : ligne {exc.lineno}, {exc.msg}") from exc

    if not isinstance(raw, list) or not raw:
        raise EvaluationError(f"{path} doit contenir une liste non vide de cas.")

    cases = []
    for index, item in enumerate(raw, start=1):
        question = item.get("question") if isinstance(item, dict) else None
        expected = item.get("expected_sources") if isinstance(item, dict) else None
        if not isinstance(question, str) or not question.strip():
            raise EvaluationError(f"Cas n°{index} : champ « question » manquant ou vide.")
        if not isinstance(expected, list) or not expected or not all(isinstance(e, str) and e for e in expected):
            raise EvaluationError(f"Cas n°{index} : « expected_sources » doit être une liste de chemins.")
        cases.append(EvalCase(question.strip(), tuple(e.strip("/") for e in expected)))
    return cases


def _matches(source: str, expected: str) -> bool:
    """Un chemin attendu peut désigner un fichier ou un dossier."""
    return source == expected or source.startswith(expected + "/")


def score_case(case: EvalCase, retrieved_sources: list[str]) -> dict:
    """Score d'un cas à partir des sources récupérées, dans l'ordre du retriever (doublons ignorés)."""
    ranked = list(dict.fromkeys(retrieved_sources))
    ranks = [rank for rank, s in enumerate(ranked, start=1) if any(_matches(s, e) for e in case.expected_sources)]
    found = [e for e in case.expected_sources if any(_matches(s, e) for s in ranked)]
    return {
        "question": case.question,
        "expected": list(case.expected_sources),
        "retrieved": ranked,
        "hit": bool(ranks),
        "reciprocal_rank": 1 / ranks[0] if ranks else 0.0,
        "recall": len(found) / len(case.expected_sources),
    }


def aggregate(rows: list[dict]) -> dict[str, float]:
    if not rows:
        raise EvaluationError("Aucun résultat à agréger.")
    return {
        "hit_rate": mean(float(r["hit"]) for r in rows),
        "mrr": mean(r["reciprocal_rank"] for r in rows),
        "recall": mean(r["recall"] for r in rows),
        "latency_avg_s": mean(r["latency_s"] for r in rows),
        "num_cases": float(len(rows)),
    }


def evaluate_retrieval(repo_root: Path, cases: list[EvalCase], settings: Settings) -> EvalReport:
    from code_assistant.retrieval import search  # import paresseux : dépendances RAG lourdes

    search(repo_root, "préchauffage", settings)  # la première recherche construit l'index BM25 : hors mesure
    rows = []
    for case in cases:
        start = time.perf_counter()
        try:
            docs = search(repo_root, case.question, settings)
        except Exception as exc:
            raise EvaluationError(f"Échec du retrieval pour « {case.question} » : {exc}") from exc
        row = score_case(case, [d.metadata.get("source", "") for d in docs])
        row["latency_s"] = time.perf_counter() - start
        rows.append(row)
    return EvalReport(aggregate(rows), rows)


# --- Juge LLM -------------------------------------------------------------------------------------

JUDGE_KEYS = ("faithfulness", "relevance")


@dataclass(frozen=True)
class Judgement:
    faithfulness: int
    relevance: int
    justification: str


def parse_judgement(raw: str) -> Judgement:
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        raise EvaluationError("Réponse du juge sans objet JSON.")
    try:
        data = json.loads(match.group(0))
    except json.JSONDecodeError as exc:
        raise EvaluationError(f"JSON du juge invalide : {exc.msg}") from exc
    for key in JUDGE_KEYS:
        value = data.get(key)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 5:
            raise EvaluationError(f"Note « {key} » invalide : {value!r}")
    return Judgement(data["faithfulness"], data["relevance"], str(data.get("justification", ""))[:500])


def judge_cases(repo_root: Path, cases: list[EvalCase], settings: Settings) -> EvalReport:
    """Génère une réponse par question puis la fait noter. Coûteux : 2 appels LLM par question."""
    from code_assistant import chains  # import paresseux : dépendances RAG lourdes

    rows: list[dict] = []
    for case in cases:
        start = time.perf_counter()
        answer, context = chains.ask_with_context(repo_root, case.question, settings)
        row = {"question": case.question, "answer_chars": len(answer.text)}
        try:
            verdict = parse_judgement(chains.judge_raw(context, case.question, answer.text, settings))
            row.update(faithfulness=verdict.faithfulness, relevance=verdict.relevance,
                       justification=verdict.justification)
        except EvaluationError as exc:  # une note illisible n'interrompt pas l'évaluation
            row["judge_error"] = str(exc)
        row["latency_s"] = time.perf_counter() - start
        rows.append(row)

    judged = [r for r in rows if "judge_error" not in r]
    if not judged:
        raise EvaluationError("Aucune réponse n'a pu être notée par le juge.")
    metrics = {f"{key}_avg": mean(r[key] for r in judged) for key in JUDGE_KEYS}
    metrics.update(judged_cases=float(len(judged)), judge_errors=float(len(rows) - len(judged)),
                   answer_latency_avg_s=mean(r["latency_s"] for r in rows))
    return EvalReport(metrics, rows)


# --- Quality gate ---------------------------------------------------------------------------------

def check_gate(metrics: dict[str, float], thresholds: dict[str, float | None]) -> list[str]:
    """Liste des seuils non atteints (vide = gate passée). Un seuil None est ignoré."""
    failures = []
    for metric, minimum in thresholds.items():
        if minimum is None:
            continue
        value = metrics.get(metric)
        if value is None:
            failures.append(f"{metric} : métrique absente (seuil {minimum})")
        elif value < minimum:
            failures.append(f"{metric} = {value:.3f} < {minimum}")
    return failures

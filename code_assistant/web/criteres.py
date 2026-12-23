"""Vérifie un dépôt contre les critères de l'utilisateur : un verdict par critère, prouvé par des lignes du code."""
from __future__ import annotations

import json
import logging
import os
import re
import subprocess
import sys
from collections.abc import Callable, Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from code_assistant import prompts
from code_assistant.chains import _describe_provider_error, raw_text
from code_assistant.config import Settings
from code_assistant.errors import CodeAssistantError, LLMError
from code_assistant.providers import get_llm, llm_available
from code_assistant.web import questions

logger = logging.getLogger(__name__)

MAX_DOCUMENT_BYTES = 5_000_000
MAX_CRITERES = 20
MAX_FICHIERS_LISTES = 300
MAX_ALERTES = 40
EN_PARALLELE = 3
EXTRACTION_TIMEOUT_S = 20
VERDICTS = {"respecte", "partiel", "non", "inverifiable"}
SANS_LLM = (
    "Aucun modèle de langage n’est configuré : Codii montre les passages les plus proches, à vous de juger."
)
_PUCE = re.compile(r"^\s*(?:[-*•●▪–]|\(?\d{1,2}(?:\.\d{1,2})*[.)]?|[a-z][.)])\s+(?=\S)", re.IGNORECASE)


class DocumentError(CodeAssistantError):
    """Document illisible. Message affichable tel quel."""


def lire_document(data: bytes) -> str:
    if data[:1024].lstrip().startswith(b"%PDF-"):
        texte = _lire_pdf(data)
    else:
        try:
            texte = data.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DocumentError("Ce fichier n’est ni un PDF ni un texte.") from exc
        if "\0" in texte:
            raise DocumentError("Ce fichier n’est ni un PDF ni un texte.")
    texte = texte.strip()
    if len(texte) < 10:
        raise DocumentError(
            "Aucun texte trouvé dans ce document. S’il est scanné, collez plutôt vos critères dans le champ de texte.")
    return texte[:60_000]


def _lire_pdf(data: bytes) -> str:
    env = {k: v for k, v in os.environ.items() if k.upper() in {"PATH", "SYSTEMROOT", "TEMP", "TMP"}}
    try:
        result = subprocess.run([sys.executable, "-I", str(Path(__file__).with_name("pdf.py"))], input=data, env=env,
                                capture_output=True, timeout=EXTRACTION_TIMEOUT_S)
    except subprocess.TimeoutExpired as exc:
        raise DocumentError("Ce PDF est trop long à lire. Collez plutôt vos critères dans le champ de texte.") from exc
    if result.returncode == 3:
        raise DocumentError("Ce PDF est protégé par un mot de passe. Retirez la protection, puis réessayez.")
    if result.returncode != 0:
        logger.warning("Lecture du PDF impossible : %s", result.stderr[-500:].decode("utf-8", "replace"))
        raise DocumentError("Ce PDF n’a pas pu être lu. Collez plutôt vos critères dans le champ de texte.")
    return result.stdout.decode("utf-8", "replace")


def decouper(texte: str) -> list[dict]:
    """Sans LLM : une puce ou un numéro ouvre un critère, les lignes suivantes le prolongent."""
    lignes = [x.strip() for x in texte.splitlines()]
    a_puces = sum(bool(_PUCE.match(x)) for x in lignes) >= 2
    criteres: list[str] = []
    for ligne in lignes:
        if not ligne:
            continue
        if _PUCE.match(ligne):
            criteres.append(_PUCE.sub("", ligne))
        elif not a_puces:
            criteres.append(ligne)
        # Après une phrase terminée, une ligne sans puce est un titre de section, pas une suite.
        elif criteres and len(criteres[-1]) < 400 and not criteres[-1].endswith((".", ";", "!", "?")):
            criteres[-1] += " " + ligne
    return [{"titre": c[:160], "detail": ""} for c in criteres if len(c) >= 8][:MAX_CRITERES]


def _json(texte: str, ouvrant: str, fermant: str):
    debut, fin = texte.find(ouvrant), texte.rfind(fermant)
    try:
        return json.loads(texte[debut:fin + 1]) if 0 <= debut < fin else None
    except json.JSONDecodeError:
        return None


def _appeler(prompt: str, settings: Settings, **variables: str) -> str:
    try:
        return raw_text((prompts.template(prompt) | get_llm(settings, questions.MAX_TOKENS)).invoke(variables))
    except CodeAssistantError:
        raise
    except Exception as exc:
        raise LLMError(_describe_provider_error(exc)) from exc


def extraire(texte: str, settings: Settings) -> list[dict]:
    if not llm_available(settings):
        return decouper(texte)
    data = _json(_appeler("web-criteres", settings, document=texte.replace("</document>", "")), "[", "]")
    criteres = [
        {"titre": str(c["titre"]).strip()[:160], "detail": str(c.get("detail") or "").strip()[:500]}
        for c in (data if isinstance(data, list) else []) if isinstance(c, dict) and str(c.get("titre") or "").strip()
    ]
    return criteres[:MAX_CRITERES]


def evaluer(racine: Path, rapport: dict, critere: dict, settings: Settings) -> dict:
    requete = f"{critere['titre']} {critere['detail']}"
    extraits, contexte = questions.contexte_pour(racine, requete, settings)
    if not llm_available(settings):
        return {"verdict": "inverifiable", "explication": SANS_LLM, "amelioration": "",
                "sources": questions.passages(extraits)}
    chemins = rapport["chemins"]
    fichiers = "\n".join(chemins[:MAX_FICHIERS_LISTES])
    if len(chemins) > MAX_FICHIERS_LISTES:
        fichiers += "\n(liste incomplète)"
    signalees = rapport["alertes"][:MAX_ALERTES]
    lignes = questions.lignes_de(racine, {a["fichier"] for a in signalees}, settings)
    alertes = "\n".join(
        f"- {a['severite']} : {a['titre']}, {a['fichier']}:{a['debut']} | "
        + "".join(lignes.get(a["fichier"], [])[a["debut"] - 1:a["debut"]]).strip()[:200]
        for a in signalees)
    data = _json(_appeler(
        "web-verdict", settings, critere=requete, context=contexte, alertes=alertes or "aucune",
        fichiers=fichiers,
    ), "{", "}")
    if not isinstance(data, dict) or data.get("verdict") not in VERDICTS:
        raise LLMError("Verdict illisible.")
    citees = data.get("sources") if isinstance(data.get("sources"), list) else []
    # Une ligne signalée par le scanner est aussi une preuve.
    sources = questions.verifier_sources(json.dumps(citees), [*extraits, *signalees])
    cites = {s["fichier"] for s in sources}
    for source in citees:
        # Un fichier hors des extraits ne prouve que sa présence : la note le dit, quoi qu'affirme le modèle.
        nom = source.get("fichier") if isinstance(source, dict) else None
        if nom in chemins and nom not in cites and len(sources) < questions.MAX_SOURCES:
            sources.append({"fichier": nom, "debut": 1, "fin": 1, "note": "Fichier présent dans le dépôt"})
            cites.add(nom)
    verdict, explication = data["verdict"], str(data.get("explication") or "")[:800]
    if verdict in {"respecte", "partiel"} and not sources:
        verdict = "inverifiable"
        explication = "Codii n’a trouvé aucune ligne qui prouve ce point. Il préfère ne pas l’affirmer."
    return {"verdict": verdict, "explication": explication, "sources": sources,
            "amelioration": "" if verdict == "respecte" else str(data.get("amelioration") or "")[:800]}


def verifier(
    racine: Path, rapport: dict, texte: str, settings: Settings, consommer: Callable[[], None]
) -> Iterator[dict]:
    """Événements : la liste des critères, puis un verdict par critère dès qu'il est prêt, puis la fin.

    `consommer` est appelé avant chaque appel au LLM et lève une exception quand le quota est épuisé.
    """
    consommer()
    criteres = extraire(texte, settings)
    if not criteres:
        yield {"type": "fin", "message": "Aucun critère vérifiable trouvé dans ce document."}
        return
    yield {"type": "criteres", "criteres": criteres}

    def traiter(critere: dict) -> dict:
        try:
            consommer()
            return evaluer(racine, rapport, critere, settings)
        except Exception as exc:
            logger.warning("Critère non vérifié : %s: %s", type(exc).__name__, exc)
            return {"verdict": "inverifiable", "amelioration": "", "sources": [],
                    "explication": "La vérification de ce critère a échoué, ou la limite d’appels est atteinte. "
                                   "Réessayez plus tard."}

    pool = ThreadPoolExecutor(max_workers=EN_PARALLELE)
    try:
        futures = {pool.submit(traiter, c): i for i, c in enumerate(criteres)}
        for future in as_completed(futures):
            yield {"type": "verdict", "rang": futures[future], **future.result()}
    finally:  # aussi quand le visiteur ferme la page : les critères restants ne sont pas facturés
        pool.shutdown(wait=False, cancel_futures=True)
    yield {"type": "fin", "message": ""}

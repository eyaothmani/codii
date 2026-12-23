"""Questions sourcées : la réponse n'est gardée que si ses citations désignent des lignes réellement fournies."""
from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

from code_assistant import prompts, retrieval
from code_assistant.chains import _describe_provider_error, raw_text
from code_assistant.config import Settings
from code_assistant.errors import CodeAssistantError, LLMError
from code_assistant.loader import SourceFile, is_env_file, iter_source_files
from code_assistant.providers import get_llm, llm_available
from code_assistant.symbols import extract_symbols
from code_assistant.web.rapport import masquer

logger = logging.getLogger(__name__)

MARQUEUR = "===SOURCES==="
SANS_PREUVE = "===AUCUNE PREUVE==="
MAX_SOURCES = 4
MAX_TOKENS = 4_000
MAX_EXCERPT_LINES = 120
FIX_CONTEXT_LINES = 40
SANS_LLM = (
    "Aucun modèle de langage n’est configuré sur ce serveur. "
    "Voici les passages du code les plus proches de la question."
)


def lire_source(racine: Path, chemin: str, settings: Settings) -> SourceFile:
    """Lit un fichier par le même parcours que l'analyse : un chemin inventé ou sortant du dépôt n'existe pas."""
    for source in iter_source_files(racine, settings.max_file_bytes):
        if source.rel_path == chemin:
            return source
    raise KeyError(chemin)


def _numeroter(lignes: list[str], debut: int) -> str:
    return "\n".join(f"{n} | {texte}" for n, texte in enumerate(lignes, start=debut)).replace("</depot>", "<\\/depot>")


def _extraits(racine: Path, question: str, settings: Settings) -> list[dict]:
    try:
        docs = retrieval.search(racine, question, settings)
    except CodeAssistantError as exc:
        logger.warning("Index vectoriel indisponible, recherche par mots seule : %s", exc)
        docs = retrieval.search(racine, question, replace(settings, retrieval_mode="bm25"))
    return [{"fichier": d.metadata["source"], "debut": d.metadata["start_line"], "fin": d.metadata["end_line"],
             "symboles": d.metadata.get("symbols", "")} for d in docs]


def _sources(racine: Path, fichiers: set[str], settings: Settings) -> dict[str, SourceFile]:
    return {s.rel_path: s for s in iter_source_files(racine, settings.max_file_bytes)
            if s.rel_path in fichiers and not is_env_file(s.path)}


def completer(extraits: list[dict], sources: dict[str, SourceFile]) -> list[dict]:
    """Étend chaque extrait à la fonction ou classe qu'il coupe, puis fusionne ceux qui se touchent."""
    resultat: list[dict] = []
    for extrait in extraits:
        debut, fin = extrait["debut"], extrait["fin"]
        for symbole in extract_symbols(sources[extrait["fichier"]]):
            coupe = symbole.start_line <= fin and symbole.end_line >= debut
            taille = max(fin, symbole.end_line) - min(debut, symbole.start_line) + 1
            if coupe and taille <= MAX_EXCERPT_LINES:
                debut, fin = min(debut, symbole.start_line), max(fin, symbole.end_line)
        voisin = next((r for r in resultat if r["fichier"] == extrait["fichier"]
                       and debut <= r["fin"] + 1 and fin >= r["debut"] - 1), None)
        if voisin:
            voisin.update(debut=min(debut, voisin["debut"]), fin=max(fin, voisin["fin"]))
        else:
            resultat.append({**extrait, "debut": debut, "fin": fin})
    return resultat


def verifier_sources(brut: str, extraits: list[dict]) -> list[dict]:
    """Garde les citations qui tombent dans un extrait fourni, ramenées à ses bornes."""
    match = re.search(r"\[.*\]", brut, re.DOTALL)
    try:
        propositions = json.loads(match.group(0)) if match else []
    except json.JSONDecodeError:
        return []
    valides: list[dict] = []
    for p in propositions if isinstance(propositions, list) else []:
        if not isinstance(p, dict) or not all(type(p.get(k)) is int for k in ("debut", "fin")):
            continue
        for e in extraits:
            debut, fin = max(p["debut"], e["debut"]), min(p["fin"], e["fin"])
            if p.get("fichier") == e["fichier"] and debut <= fin:
                source = {"fichier": e["fichier"], "debut": debut, "fin": fin, "note": str(p.get("note", ""))[:80]}
                if source not in valides:
                    valides.append(source)
                break
    return valides[:MAX_SOURCES]


def passages(extraits: list[dict]) -> list[dict]:
    return [{"fichier": e["fichier"], "debut": e["debut"], "fin": e["fin"],
             "note": _noms(e["symboles"]) or "Passage proche"} for e in extraits[:3]]


def _noms(symboles: str) -> str:
    utiles = [s for s in symboles.split(", ") if s and not s.startswith("__")]
    return ", ".join(dict.fromkeys(utiles[:3]))[:80]


def lignes_de(racine: Path, fichiers: set[str], settings: Settings) -> dict[str, list[str]]:
    return {chemin: masquer(s).split("\n") for chemin, s in _sources(racine, fichiers, settings).items()}


def contexte_pour(racine: Path, question: str, settings: Settings) -> tuple[list[dict], str]:
    """(extraits étendus aux fonctions entières, texte numéroté et masqué pour le LLM)."""
    extraits = _extraits(racine, question, settings)
    sources_lues = _sources(racine, {e["fichier"] for e in extraits}, settings)
    contenus = {chemin: masquer(s).split("\n") for chemin, s in sources_lues.items()}
    extraits = completer([e for e in extraits if e["fichier"] in contenus], sources_lues)
    contexte = "\n\n".join(
        f"### {e['fichier']}\n" + _numeroter(contenus[e["fichier"]][e["debut"] - 1:e["fin"]], e["debut"])
        for e in extraits
    )
    return extraits, contexte


def _sans_llm(extraits: list[dict]) -> dict:
    sources = passages(extraits)
    return {"type": "fin", "statut": "ok" if sources else "sans-preuve", "reponse": SANS_LLM, "sources": sources}


def repondre(racine: Path, question: str, settings: Settings) -> Iterator[dict]:
    """Événements : {"type": "texte", "delta"} au fil de l'écriture, puis un unique {"type": "fin", ...}."""
    extraits, contexte = contexte_pour(racine, question, settings)
    if not extraits:
        yield {"type": "fin", "statut": "sans-preuve"}
        return
    if not llm_available(settings):
        yield _sans_llm(extraits)
        return
    chaine = prompts.template("web-question") | get_llm(settings, MAX_TOKENS)
    recu, envoye = "", 0
    try:
        for morceau in chaine.stream({"context": contexte, "question": question}):
            recu += raw_text(morceau)
            # Retient la fin du texte tant qu'elle peut être le début d'un marqueur « === ».
            limite = recu.find("===")
            if limite < 0:
                limite = len(recu) - 2
            if limite > envoye:
                yield {"type": "texte", "delta": recu[envoye:limite]}
                envoye = limite
    except Exception as exc:
        raise LLMError(_describe_provider_error(exc)) from exc
    reponse, separateur, queue = recu.partition(MARQUEUR)
    sources = verifier_sources(queue, extraits) if separateur else []
    reponse = reponse.strip()
    if SANS_PREUVE in recu or not reponse or not sources:
        yield {"type": "fin", "statut": "sans-preuve"}
        return
    yield {"type": "fin", "statut": "ok", "reponse": reponse, "sources": sources}


def proposer_correctif(racine: Path, alerte: dict, settings: Settings) -> dict:
    """{"correctif", "debut", "fin"} ou {"impossible": raison}. Le résultat reste une proposition à relire."""
    lignes = masquer(lire_source(racine, alerte["fichier"], settings)).split("\n")
    premiere = max(1, alerte["debut"] - FIX_CONTEXT_LINES)
    derniere = min(len(lignes), alerte["fin"] + FIX_CONTEXT_LINES)
    chaine = prompts.template("web-correctif") | get_llm(settings, MAX_TOKENS)
    try:
        message = chaine.invoke({
            "titre": alerte["titre"], "detail": alerte["detail"],
            "fichier": alerte["fichier"], "ligne": alerte["debut"],
            "context": _numeroter(lignes[premiere - 1:derniere], premiere),
        })
    except Exception as exc:
        raise LLMError(_describe_provider_error(exc)) from exc
    match = re.search(r"\{.*\}", raw_text(message), re.DOTALL)
    try:
        data = json.loads(match.group(0)) if match else {}
    except json.JSONDecodeError:
        data = {}
    if isinstance(data.get("impossible"), str):
        return {"impossible": data["impossible"][:300]}
    debut, fin, code = data.get("debut"), data.get("fin"), data.get("code")
    valide = type(debut) is int and type(fin) is int and isinstance(code, str) and premiere <= debut <= fin <= derniere
    # Le correctif doit porter sur les lignes signalées, sinon il corrige autre chose.
    if not valide or debut > alerte["fin"] or fin < alerte["debut"]:
        raise LLMError("Le modèle n’a pas proposé de correctif exploitable. Réessayez.")
    return {"correctif": code.strip("\n"), "debut": debut, "fin": fin}

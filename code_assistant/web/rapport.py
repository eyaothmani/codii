"""Construit le rapport affiché : alertes en clair, notes, verdict."""
from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass

from code_assistant.loader import SourceFile, is_secondary
from code_assistant.scanners import Finding
from code_assistant.scanners.secrets import redact_text
from code_assistant.web.regles import PAR_DEFAUT, REGLES, correctif_automatique

SEVERITES = {"critical": "Critique", "high": "Élevé", "medium": "Moyen", "low": "Faible"}
ORDRE = {"Critique": 0, "Élevé": 1, "Moyen": 2, "Faible": 3}
POIDS = {"Critique": 45, "Élevé": 18, "Moyen": 6, "Faible": 1.5}
CATEGORIES = ("Architecture", "Sécurité", "Qualité")
LONG_FILE_LINES = 800
MAX_ALERTES = 200


@dataclass(frozen=True)
class Alerte:
    id: str
    severite: str
    categorie: str
    titre: str
    fichier: str
    debut: int
    fin: int
    risque: str
    detail: str
    detection: str = ""
    solution: str = ""
    correctif: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)


def masquer(source: SourceFile) -> str:
    """Contenu montré à l'écran et au LLM : secrets masqués, numéros de lignes conservés."""
    return redact_text(source.content, is_config=source.language is None)


def _alerte(rule_id: str, severite: str, fichier: str, ligne: int, detail: str, correctif: str | None = None) -> Alerte:
    regle = REGLES.get(rule_id, PAR_DEFAUT)
    risque = regle.risque
    if is_secondary(fichier) and severite != "Faible":
        severite = "Faible"
        risque += " Le fichier fait partie des tests ou des exemples, d’où la sévérité réduite."
    ident = hashlib.sha256(f"{rule_id}|{fichier}|{ligne}|{detail}".encode()).hexdigest()[:12]
    return Alerte(ident, severite, regle.categorie, regle.titre, fichier, ligne, ligne, risque, detail,
                  regle.detection, regle.solution, correctif)


def depuis_finding(finding: Finding, source: SourceFile | None) -> Alerte:
    correctif = None
    if source is not None:
        lignes = source.content.split("\n")
        if 0 < finding.line <= len(lignes):
            correctif = correctif_automatique(finding.rule_id, source.language, lignes[finding.line - 1])
    return _alerte(finding.rule_id, SEVERITES[finding.severity], finding.file, finding.line, finding.message, correctif)


def architecture(sources: list[SourceFile], modules: list[dict], cycles: list[list[str]]) -> list[Alerte]:
    alertes = []
    for source in sources:
        lines = source.content.count("\n") + 1
        is_code = source.language not in (None, "markdown", "html") and not is_secondary(source.rel_path)
        if is_code and lines > LONG_FILE_LINES:
            alertes.append(_alerte("large-file", "Faible", source.rel_path, 1, f"{lines} lignes dans un seul fichier."))
    files = {m["id"]: m["fichiers"] for m in modules}
    for cycle in cycles:
        first = next((files[m][0] for m in cycle if m in files), None)
        if first:
            alertes.append(_alerte("import-cycle", "Moyen", first, 1, f"Boucle entre {', '.join(cycle[:6])}."))
    return alertes


def trier(alertes: list[Alerte]) -> list[Alerte]:
    return sorted(alertes, key=lambda a: (ORDRE[a.severite], a.fichier, a.debut))


def noter(alertes: list[Alerte], lignes: int) -> tuple[int, dict[str, int]]:
    """Chaque alerte retire des points selon sa sévérité ; un grand dépôt a droit à plus d'alertes mineures.

    Une alerte critique plafonne la sécurité et la note globale, quelle que soit la taille du dépôt.
    """
    tolerance = max(1.0, math.sqrt(lignes / 1000))
    scores = {}
    for categorie in CATEGORIES:
        penalty = sum(POIDS[a.severite] for a in alertes if a.categorie == categorie)
        scores[categorie] = round(100 * math.exp(-penalty / (100 * tolerance)))
    critique = any(a.severite == "Critique" for a in alertes)
    if critique:
        for categorie in {a.categorie for a in alertes if a.severite == "Critique"}:
            scores[categorie] = min(scores[categorie], 40)
    note = round(0.5 * scores["Sécurité"] + 0.25 * scores["Architecture"] + 0.25 * scores["Qualité"])
    return (min(note, 55) if critique else note), scores


def _pluriel(n: int, mot: str) -> str:
    return f"{n} {mot}{'s' if n > 1 else ''}"


def verdict(note: int, alertes: list[Alerte], fichiers: int, modules: int, cycles: int) -> tuple[str, str]:
    nombre = {s: sum(a.severite == s for a in alertes) for s in ORDRE}
    if nombre["Critique"]:
        titre = "À corriger avant la mise en ligne"
    elif nombre["Élevé"]:
        titre = "Des points sérieux à traiter"
    elif alertes:
        titre = "Base saine, quelques points à revoir"
    else:
        titre = "Rien à signaler"
    base = f"{_pluriel(fichiers, 'fichier')} lus, {_pluriel(modules, 'module')} repérés"
    base = base.replace("1 fichier lus", "1 fichier lu").replace("1 module repérés", "1 module repéré")
    liens = "aucune boucle entre eux" if not cycles else f"{_pluriel(cycles, 'boucle')} de dépendances"
    urgent = nombre["Critique"] + nombre["Élevé"]
    if urgent:
        accord = "alertes demandent une correction rapide" if urgent > 1 else "alerte demande une correction rapide"
        suite = f"{urgent} {accord}."
    elif alertes:
        suite = "Aucune alerte critique ou élevée."
    else:
        suite = "Le scanner n’a trouvé aucune alerte."
    return titre, f"{base}, {liens}. {suite}"

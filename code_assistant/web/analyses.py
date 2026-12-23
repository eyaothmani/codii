"""Analyses en arrière-plan. Chaque étape publie des événements que l'interface rejoue."""
from __future__ import annotations

import json
import logging
import queue
import re
import secrets
import threading
import time
from dataclasses import dataclass, field, replace
from pathlib import Path

from code_assistant import indexer, retrieval, tracking
from code_assistant.config import Settings
from code_assistant.errors import Cancelled, CodeAssistantError, RepositoryError
from code_assistant.loader import SourceFile, iter_source_files
from code_assistant.scanners import Finding, scan_file, skipped_finding
from code_assistant.web import carte, github, rapport

logger = logging.getLogger(__name__)

VERSION = 1  # à augmenter quand le format ou les règles du rapport changent : les anciens rapports sont refaits
MAX_WAITING = 5
JOB_TTL_S = 3600
_ID = re.compile(r"[A-Za-z0-9._-]{1,180}")


@dataclass
class Analyse:
    ref: github.RepoRef
    id: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    creee: float = field(default_factory=time.time)
    evenements: list[dict] = field(default_factory=list)
    annulee: threading.Event = field(default_factory=threading.Event)
    terminee: bool = False

    def publier(self, type_: str, **donnees) -> None:
        self.evenements.append({"type": type_, **donnees})

    def verifier(self) -> None:
        if self.annulee.is_set():
            raise Cancelled("Analyse annulée.")


class Depots:
    """Rapports et copies de travail sur disque : `data_dir/depots/<id>/{source,rapport.json}`."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.racine = settings.data_dir / "depots"
        self._verrou = threading.RLock()

    def dossier(self, depot_id: str) -> Path:
        # L'identifiant vient de l'URL : seuls les caractères d'un nom de dossier simple passent.
        if not _ID.fullmatch(depot_id) or depot_id.startswith("."):
            raise KeyError(depot_id)
        return self.racine / depot_id

    def source(self, depot_id: str) -> Path:
        return self.dossier(depot_id) / "source"

    def lire(self, depot_id: str) -> dict:
        try:
            data = json.loads((self.dossier(depot_id) / "rapport.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise KeyError(depot_id) from exc
        if data.get("version") != VERSION:
            raise KeyError(depot_id)
        return data

    def ecrire(self, data: dict) -> None:
        with self._verrou:
            target = self.dossier(data["id"]) / "rapport.json"
            temporary = target.with_suffix(".tmp")
            temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            temporary.replace(target)

    def enregistrer_correctif(self, depot_id: str, alerte_id: str, correctif: dict) -> None:
        with self._verrou:
            data = self.lire(depot_id)
            for alerte in data["alertes"]:
                if alerte["id"] == alerte_id:
                    alerte.update(correctif)
            self.ecrire(data)

    def liste(self) -> list[dict]:
        if not self.racine.is_dir():
            return []
        found = []
        for folder in self.racine.iterdir():
            try:
                data = self.lire(folder.name)
            except KeyError:
                continue
            pire = data["alertes"][0]["severite"] if data["alertes"] else None
            found.append({k: data[k] for k in ("id", "proprietaire", "nom", "description", "note", "date")}
                         | {"nombre": data["nombre_alertes"], "pire": pire})
        return sorted(found, key=lambda d: d["date"], reverse=True)

    def supprimer(self, depot_id: str) -> None:
        source = self.source(depot_id)
        retrieval.forget(source, self.settings)
        if self.settings.retrieval_mode != "bm25":
            try:
                indexer.delete_index(source, self.settings)
            except Exception as exc:
                logger.warning("Index de %s non supprimé : %s", depot_id, exc)
        github.remove_tree(self.dossier(depot_id))

    def elaguer(self) -> None:
        for ancien in self.liste()[self.settings.web_max_repos:]:
            self.supprimer(ancien["id"])


def _deplacer(origine: Path, cible: Path) -> None:
    """Sous Windows, l'antivirus peut tenir un fichier tout juste écrit : on insiste un peu."""
    for essai in range(10):
        try:
            origine.replace(cible)
            return
        except PermissionError:
            if essai == 9:
                raise
            time.sleep(0.3)


class Moteur:
    """Une analyse à la fois : l'indexation occupe tout le processeur."""

    def __init__(self, settings: Settings) -> None:
        # Les exclusions du .env visent le dépôt de l'utilisateur, pas ceux des visiteurs. Sans autolog, les questions
        # et documents des visiteurs ne sont pas recopiés dans les traces MLflow.
        self.settings = settings = replace(settings, exclude_patterns=(), mlflow_langchain_autolog=False)
        self.depots = Depots(settings)
        self._analyses: dict[str, Analyse] = {}
        self._file: queue.Queue[Analyse] = queue.Queue(maxsize=MAX_WAITING)
        self._verrou = threading.Lock()
        self._ouvrier: threading.Thread | None = None

    def lancer(self, ref: github.RepoRef) -> Analyse:
        analyse = Analyse(ref)
        with self._verrou:
            limite = time.time() - JOB_TTL_S
            self._analyses = {k: a for k, a in self._analyses.items() if a.creee > limite or not a.terminee}
            try:
                self._file.put_nowait(analyse)
            except queue.Full as exc:
                raise RepositoryError("Trop d’analyses en attente. Réessayez dans quelques minutes.") from exc
            self._analyses[analyse.id] = analyse
            if self._ouvrier is None or not self._ouvrier.is_alive():
                self._ouvrier = threading.Thread(target=self._travailler, name="codii-analyses", daemon=True)
                self._ouvrier.start()
        return analyse

    def trouver(self, analyse_id: str) -> Analyse:
        return self._analyses[analyse_id]

    def _travailler(self) -> None:
        while True:
            analyse = self._file.get()
            try:
                analyse.verifier()
                self._analyser(analyse)
            except Cancelled:
                analyse.publier("annulee")
            except RepositoryError as exc:
                analyse.publier("echec", message=str(exc))
            except CodeAssistantError as exc:
                logger.error("Analyse de %s : %s", analyse.ref.url, exc)
                analyse.publier("echec", message="L’indexation a échoué sur le serveur. Consultez ses journaux.")
            except Exception:
                logger.exception("Analyse de %s", analyse.ref.url)
                analyse.publier("echec", message="Une erreur interne a interrompu l’analyse.")
            finally:
                analyse.terminee = True

    def _analyser(self, analyse: Analyse) -> None:
        settings, ref = self.settings, analyse.ref
        travail = settings.data_dir / "travail" / secrets.token_hex(8)
        travail.parent.mkdir(parents=True, exist_ok=True)
        try:
            analyse.publier("etape", etape="Clonage", total=3)
            analyse.publier("journal", etape="Clonage", texte=f"github.com/{ref.owner}/{ref.name}")
            commit = github.clone(ref, travail, settings.web_max_mb * 1_000_000, settings.web_clone_timeout_s,
                                  analyse.verifier)
            analyse.publier("journal", etape="Clonage", texte="dernière version reçue")
            analyse.publier("journal", etape="Clonage", texte=f"version {commit}")

            depot_id = f"{ref.owner}--{ref.name}--{commit}".lower()
            dossier = self.depots.dossier(depot_id)
            with tracking.run("web.analyse", settings, {"repo": f"{ref.owner}/{ref.name}"}) as run:
                try:
                    existant = self.depots.lire(depot_id)
                except KeyError:
                    existant = None
                if existant is None:
                    github.remove_tree(dossier)
                    dossier.mkdir(parents=True)
                    _deplacer(travail, dossier / "source")
                self._etudier(analyse, depot_id, commit, existant, run)
            self.depots.elaguer()
        finally:
            github.remove_tree(travail)

    def _deja_indexe(self, racine: Path) -> bool:
        try:
            indexer.load_index(racine, self.settings)
            return True
        except CodeAssistantError:
            return False

    def _etudier(self, analyse: Analyse, depot_id: str, commit: str, existant: dict | None, run: tracking.Run) -> None:
        settings, racine = self.settings, self.depots.source(depot_id)
        findings: list[Finding] = []
        sources: list[SourceFile] = []
        for source in iter_source_files(racine, settings.max_file_bytes,
                                        on_skip=lambda rel, reason: findings.append(skipped_finding(rel, reason))):
            sources.append(source)
            if len(sources) > settings.web_max_files:
                github.remove_tree(self.depots.dossier(depot_id))
                raise RepositoryError(f"Ce dépôt dépasse la limite de {settings.web_max_files} fichiers.")
        if not sources:
            github.remove_tree(self.depots.dossier(depot_id))
            raise RepositoryError("Aucun fichier de code reconnu dans ce dépôt.")

        modules, cycles = carte.construire(sources)
        analyse.publier("carte", modules=modules)
        analyse.publier("etape", etape="Scan", total=len(sources))
        alertes = [rapport.depuis_finding(f, None) for f in findings]
        for alerte in alertes:
            analyse.publier("alerte", alerte=alerte.to_dict())
        for source in sources:
            analyse.verifier()
            nombre = source.content.count("\n") + 1
            analyse.publier("journal", etape="Scan", texte=f"{source.rel_path} ({nombre} lignes)",
                            fichier=source.rel_path)
            trouves = scan_file(source)
            findings += trouves
            for finding in trouves:
                alerte = rapport.depuis_finding(finding, source)
                alertes.append(alerte)
                analyse.publier("alerte", alerte=alerte.to_dict())
        tracking.log_findings(run, findings)

        analyse.publier("etape", etape="Indexation", total=len(sources))

        def suivre(chemin: str) -> None:
            analyse.verifier()
            analyse.publier("journal", etape="Indexation", texte=chemin)

        # En mode bm25, l'index se construit en mémoire à la première question : rien à attendre ici.
        if settings.retrieval_mode == "bm25" or (existant is not None and self._deja_indexe(racine)):
            for source in sources:
                suivre(source.rel_path)
        else:
            try:
                indexer.ingest_repository(racine, settings, on_file=suivre)
            except Cancelled:
                raise
            except CodeAssistantError as exc:  # modèle d'embedding absent : le rapport et la recherche par mots restent
                logger.warning("Index vectoriel indisponible, recherche par mots seule : %s", exc)
                analyse.publier("journal", etape="Indexation", texte="modèle indisponible, recherche par mots seule")
        retrieval.forget(racine, settings)

        analyse.publier("etape", etape="Rapport", total=3)
        lignes = sum(s.content.count("\n") + 1 for s in sources)
        alertes = rapport.trier(alertes + rapport.architecture(sources, modules, cycles))
        note, scores = rapport.noter(alertes, lignes)
        analyse.publier("journal", etape="Rapport", texte="notes par thème")
        titre, resume = rapport.verdict(note, alertes, len(sources), len(modules), len(cycles))
        analyse.publier("journal", etape="Rapport", texte="carte des modules")
        if existant is None:
            self.depots.ecrire({
                "version": VERSION, "id": depot_id, "proprietaire": analyse.ref.owner, "nom": analyse.ref.name,
                "description": f"{analyse.ref.owner}, {len(sources)} fichiers, {lignes} lignes",
                "commit": commit, "date": time.time(),
                "note": note, "verdict": titre, "resume": resume, "scores": scores,
                "chemins": [s.rel_path for s in sources], "nombre_alertes": len(alertes),
                "alertes": [a.to_dict() for a in alertes[:rapport.MAX_ALERTES]], "modules": modules,
            })
        run.log_metrics({"files": len(sources), "note": note})
        analyse.publier("journal", etape="Rapport", texte="rapport enregistré")
        analyse.publier("fin", depot=depot_id)

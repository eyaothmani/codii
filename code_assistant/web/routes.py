"""Routes de l'interface. Publiques mais bornées : aucun chemin local accepté, quotas par visiteur et par jour."""
from __future__ import annotations

import json
import logging
import threading
import time
from collections import defaultdict, deque
from collections.abc import Iterator
from pathlib import Path

from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from code_assistant.config import Settings
from code_assistant.errors import CodeAssistantError, RepositoryError
from code_assistant.providers import llm_available
from code_assistant.web import criteres, questions
from code_assistant.web.analyses import Moteur
from code_assistant.web.github import parse_url
from code_assistant.web.rapport import masquer

logger = logging.getLogger(__name__)

HEURE, JOUR = 3600, 86_400
CSP = (
    "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; font-src 'self'; "
    "connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
SECURITY_HEADERS = {
    "Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff", "Referrer-Policy": "no-referrer",
}


class Quotas:
    """Fenêtres glissantes en mémoire. Suffisant pour un processus ; plusieurs workers demandent Redis."""

    def __init__(self) -> None:
        self._passages: dict[tuple[str, str], deque[float]] = defaultdict(deque)
        self._verrou = threading.Lock()

    def prendre(self, quoi: str, qui: str, maximum: int, fenetre_s: int) -> None:
        maintenant = time.monotonic()
        with self._verrou:
            if len(self._passages) > 10_000:
                self._passages = defaultdict(deque, {
                    k: v for k, v in self._passages.items() if v and v[-1] > maintenant - JOUR})
            passages = self._passages[(quoi, qui)]
            while passages and passages[0] <= maintenant - fenetre_s:
                passages.popleft()
            if len(passages) >= maximum:
                raise HTTPException(429, "Limite atteinte pour le moment. Réessayez plus tard.")
            passages.append(maintenant)


class AnalyseRequest(BaseModel):
    url: str = Field(min_length=1, max_length=300)


class QuestionWeb(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def creer_routes(settings: Settings) -> APIRouter:
    router = APIRouter(prefix="/web", tags=["interface"])
    moteur, quotas = Moteur(settings), Quotas()
    settings = moteur.settings

    def visiteur(request: Request) -> str:
        return request.client.host if request.client else "inconnu"

    def appel_llm(request: Request) -> None:
        if llm_available(settings):
            quotas.prendre("llm-jour", "tous", settings.web_llm_calls_per_day, JOUR)
            quotas.prendre("llm", visiteur(request), settings.web_llm_calls_per_hour, HEURE)

    def rapport_de(depot_id: str) -> dict:
        try:
            return moteur.depots.lire(depot_id)
        except KeyError as exc:
            raise HTTPException(404, "Ce rapport n’existe plus. Relancez l’analyse du dépôt.") from exc

    @router.get("/etat")
    def etat() -> dict:
        return {"llm": llm_available(settings), "recherche": settings.retrieval_mode}

    @router.post("/analyses", status_code=202)
    def lancer(req: AnalyseRequest, request: Request) -> dict:
        try:
            ref = parse_url(req.url)
            quotas.prendre("analyse", visiteur(request), settings.web_analyses_per_hour, HEURE)
            analyse = moteur.lancer(ref)
        except RepositoryError as exc:
            raise HTTPException(400, str(exc)) from exc
        return {"id": analyse.id, "nom": ref.name, "proprietaire": ref.owner}

    @router.get("/analyses/{analyse_id}")
    def suivre(analyse_id: str, depuis: int = 0) -> dict:
        try:
            analyse = moteur.trouver(analyse_id)
        except KeyError as exc:
            raise HTTPException(404, "Cette analyse n’existe plus. Relancez-la.") from exc
        evenements = analyse.evenements[max(0, depuis):]
        return {"nom": analyse.ref.name, "proprietaire": analyse.ref.owner, "evenements": evenements,
                "suivant": max(0, depuis) + len(evenements)}

    @router.delete("/analyses/{analyse_id}", status_code=204)
    def annuler(analyse_id: str) -> None:
        try:
            moteur.trouver(analyse_id).annulee.set()
        except KeyError:
            return

    @router.get("/depots")
    def lister() -> list[dict]:
        return moteur.depots.liste()

    @router.get("/depots/{depot_id}")
    def ouvrir(depot_id: str) -> dict:
        return rapport_de(depot_id)

    @router.get("/depots/{depot_id}/fichier")
    def fichier(depot_id: str, chemin: str) -> dict:
        rapport_de(depot_id)
        try:
            source = questions.lire_source(moteur.depots.source(depot_id), chemin, settings)
        except (KeyError, CodeAssistantError) as exc:
            raise HTTPException(404, "Fichier introuvable dans ce dépôt.") from exc
        return {"chemin": chemin, "contenu": masquer(source)}

    @router.post("/depots/{depot_id}/questions")
    def demander(depot_id: str, req: QuestionWeb, request: Request) -> StreamingResponse:
        rapport_de(depot_id)
        appel_llm(request)

        def flux() -> Iterator[str]:
            try:
                for evenement in questions.repondre(moteur.depots.source(depot_id), req.question, settings):
                    yield json.dumps(evenement, ensure_ascii=False) + "\n"
            except Exception as exc:  # la réponse HTTP a déjà commencé : l'erreur voyage dans le flux
                logger.error("Question sur %s : %s: %s", depot_id, type(exc).__name__, exc)
                yield json.dumps({"type": "fin", "statut": "erreur"}) + "\n"

        return StreamingResponse(flux(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})

    @router.post("/depots/{depot_id}/criteres")
    async def verifier(depot_id: str, request: Request) -> StreamingResponse:
        """Corps brut : un PDF ou du texte UTF-8."""
        rapport = rapport_de(depot_id)
        data = bytearray()
        async for morceau in request.stream():
            data += morceau
            if len(data) > criteres.MAX_DOCUMENT_BYTES:
                raise HTTPException(413, "Ce document dépasse 5 Mo.")
        quotas.prendre("document", visiteur(request), settings.web_analyses_per_hour, HEURE)

        def flux() -> Iterator[str]:
            try:
                texte = criteres.lire_document(bytes(data))
                for evenement in criteres.verifier(moteur.depots.source(depot_id), rapport, texte, settings,
                                                   lambda: appel_llm(request)):
                    yield json.dumps(evenement, ensure_ascii=False) + "\n"
            except criteres.DocumentError as exc:
                yield json.dumps({"type": "fin", "message": str(exc)}, ensure_ascii=False) + "\n"
            except HTTPException as exc:
                yield json.dumps({"type": "fin", "message": exc.detail}, ensure_ascii=False) + "\n"
            except Exception as exc:
                logger.error("Critères sur %s : %s: %s", depot_id, type(exc).__name__, exc)
                message = "La vérification a échoué. Réessayez dans un instant."
                yield json.dumps({"type": "fin", "message": message}, ensure_ascii=False) + "\n"

        return StreamingResponse(flux(), media_type="application/x-ndjson", headers={"Cache-Control": "no-store"})

    @router.post("/depots/{depot_id}/alertes/{alerte_id}/correctif")
    def corriger(depot_id: str, alerte_id: str, request: Request) -> dict:
        alerte = next((a for a in rapport_de(depot_id)["alertes"] if a["id"] == alerte_id), None)
        if alerte is None:
            raise HTTPException(404, "Alerte introuvable.")
        if alerte["correctif"]:
            return {k: alerte[k] for k in ("correctif", "debut", "fin")}
        if not llm_available(settings):
            raise HTTPException(503, "Aucun modèle de langage n’est configuré sur ce serveur.")
        appel_llm(request)
        try:
            resultat = questions.proposer_correctif(moteur.depots.source(depot_id), alerte, settings)
        except (CodeAssistantError, KeyError) as exc:
            logger.error("Correctif %s : %s", alerte_id, exc)
            raise HTTPException(502, "Le correctif n’a pas pu être généré. Réessayez.") from exc
        if "correctif" in resultat:
            moteur.depots.enregistrer_correctif(depot_id, alerte_id, resultat)
        return resultat

    return router


def installer(app: FastAPI, settings: Settings, statique: Path) -> None:
    app.include_router(creer_routes(settings))
    racine = statique.resolve()
    index = racine / "index.html"

    @app.middleware("http")
    async def entetes(request: Request, call_next):
        response = await call_next(request)
        # La documentation interactive charge ses scripts depuis un CDN : elle garde ses propres règles.
        if not request.url.path.startswith(("/docs", "/redoc")):
            for nom, valeur in SECURITY_HEADERS.items():
                response.headers.setdefault(nom, valeur)
        return response

    @app.get("/{chemin:path}", include_in_schema=False)
    def page(chemin: str):
        if chemin.startswith("web/"):
            return JSONResponse({"detail": "Route inconnue."}, status_code=404)
        if not index.is_file():
            return JSONResponse(
                {"detail": "Interface non construite. Dans frontend/ : npm install, puis npm run build."},
                status_code=503)
        try:
            cible = (racine / chemin).resolve()
            existe = chemin and cible.is_relative_to(racine) and cible.is_file()
        except (ValueError, OSError):
            existe = False
        if existe:
            cache = "public, max-age=31536000, immutable" if chemin.startswith("assets/") else "no-cache"
            return FileResponse(cible, headers={"Cache-Control": cache})
        # Adresses de l'interface (/depot/…) : c'est React qui choisit l'écran.
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

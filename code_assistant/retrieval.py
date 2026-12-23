"""Recherche des extraits : BM25 (mots exacts) et vecteurs (sens), fusionnés par rang réciproque (RRF)."""
from __future__ import annotations

import logging
import math
import re
import threading
import unicodedata
from collections import Counter, OrderedDict, defaultdict
from collections.abc import Hashable, Iterable
from functools import lru_cache
from pathlib import Path

from langchain_core.documents import Document

from code_assistant import indexer
from code_assistant.config import Settings
from code_assistant.errors import IngestionError
from code_assistant.loader import is_env_file, is_secondary, iter_source_files

logger = logging.getLogger(__name__)

K1, B = 1.5, 0.75
RRF_K = 60
CANDIDATES_FACTOR = 4
SECONDARY_WEIGHT = 0.7  # tests et docs répètent les mots de la question sans montrer le code qui répond
_ASKS_SECONDARY = frozenset({"test", "exemple", "example", "documentation", "doc", "changelog", "historique"})
MAX_PER_FILE = 3  # au-delà, un seul gros fichier occuperait tout le contexte
MAX_CACHED_INDEXES = 8

_WORD = re.compile(r"[^\W_]+")
_CAMEL = re.compile(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])")
STOPWORDS = frozenset(
    "a an and are as at be by for from how in is it of on or that the this to what when where which with "
    "au aux avec ce ces cette comment dans de des du elle en est et il ils je l la le les leur mais ne nous on ou "
    "par pas pour qu que quel quelle quelles quels qui quoi sa se ses si son sont sur t un une vous y "
    "chaque def return self import".split()
)


def tokenize(text: str) -> list[str]:
    """Mots sans accents ni pluriel, identifiants découpés : `resolve_repo` et `resolveRepo` -> resolve, repo."""
    tokens = []
    for word in _WORD.findall(_CAMEL.sub(" ", text)):
        plain = unicodedata.normalize("NFD", word.lower())
        plain = "".join(c for c in plain if not unicodedata.combining(c))
        if plain in STOPWORDS or (len(plain) < 2 and not plain.isdigit()):
            continue
        tokens.append(plain[:-1] if len(plain) > 3 and plain[-1] in "sx" else plain)
    return tokens


# Les questions sont en français, les identifiants presque toujours en anglais. Vocabulaire courant du
# développement, sans terme propre à un projet. Clés et valeurs passent par `tokenize`.
GLOSSAIRE = {
    "abonnement": "subscribe subscription", "afficher": "render display show", "ajouter": "add append insert",
    "analyser": "parse analyze", "annuler": "cancel abort", "appel": "call", "appeler": "call",
    "attendre": "wait await", "authentification": "auth login", "authentifier": "auth login",
    "autorisation": "auth permission", "base": "database db", "bibliotheque": "library", "boucle": "loop",
    "bouton": "button", "cache": "cache", "casse": "case", "certificat": "certificate cert ssl tls",
    "chaine": "string chain", "changer": "change update", "charger": "load", "chemin": "path",
    "chiffrer": "encrypt cipher", "cle": "key", "commande": "command order", "comparer": "compare",
    "compresser": "compress gzip", "compter": "count", "configuration": "config settings",
    "connexion": "connection connect login", "construire": "build", "contenu": "content body",
    "convertir": "convert", "convertisseur": "converter", "copier": "copy", "corps": "body", "couleur": "color",
    "creer": "create new make", "decoder": "decode", "decompresser": "decompress extract",
    "deconnexion": "logout disconnect", "defaut": "default", "delai": "timeout delay", "demarrage": "startup",
    "demarrer": "start init", "dependance": "dependency", "deplacer": "move", "dernier": "last", "donnee": "data",
    "dossier": "directory folder", "droit": "permission", "duree": "duration", "echappement": "escape",
    "echapper": "escape", "echec": "failure error", "ecouter": "listen", "ecrire": "write", "en-tête": "header",
    "encodage": "encoding charset", "encoder": "encode", "enregistrer": "save register store", "entete": "header",
    "envoi": "send", "envoyer": "send post", "erreur": "error exception", "etat": "state status",
    "evenement": "event", "executer": "execute run", "expiration": "expire timeout", "expirer": "expire",
    "exporter": "export", "fenetre": "window", "fermer": "close", "fichier": "file", "file": "queue",
    "filtrer": "filter", "flux": "stream", "fonction": "function", "formater": "format", "formulaire": "form",
    "fuite": "leak", "gerer": "handle manage", "hachage": "hash digest", "heure": "time", "horodatage": "timestamp",
    "hote": "host", "identifiant": "id identifier credential", "importer": "import", "indexer": "index",
    "installer": "install setup", "jeton": "token", "journal": "log logger", "journaliser": "log logger",
    "lancer": "run start launch raise", "langue": "language locale", "lien": "link", "limite": "limit max",
    "lire": "read get", "liste": "list", "mandataire": "proxy", "memoire": "memory", "message": "message",
    "mesurer": "measure metric", "mettre": "set", "modele": "model", "modifier": "update edit modify",
    "motdepasse": "password", "moteur": "engine", "nettoyer": "clean clear", "nom": "name", "nouveau": "new retry",
    "objet": "object", "ouvrir": "open", "page": "page", "paiement": "payment", "panier": "cart basket",
    "parametre": "parameter setting param", "parcourir": "walk iterate", "partager": "share", "passe": "password",
    "piece": "file attachment", "pilote": "driver", "planifier": "schedule", "police": "font", "premier": "first",
    "privilege": "permission role", "prix": "price", "projet": "project", "publier": "publish",
    "rafraichir": "refresh", "recherche": "search find", "rechercher": "search find",
    "recuperer": "get fetch retrieve", "redirection": "redirect", "rediriger": "redirect", "reessayer": "retry",
    "remplacer": "replace", "reponse": "response reply answer", "requete": "request query", "reseau": "network",
    "resoudre": "resolve", "role": "role", "route": "route", "sauvegarder": "save", "selectionner": "select",
    "serveur": "server", "session": "session", "signature": "signature sign", "signer": "sign", "statut": "status",
    "supprimer": "delete remove", "synchroniser": "sync", "tableau": "array table", "tache": "task",
    "taille": "size length", "telechargement": "download", "telecharger": "download", "teste": "test",
    "tester": "test", "texte": "text string", "traduire": "translate", "transformer": "transform", "trier": "sort",
    "trouver": "find", "utilisateur": "user", "valeur": "value", "validation": "validate check",
    "valider": "validate valid check", "verification": "verify check", "verifier": "verify check validate",
    "verrou": "lock", "version": "version", "vide": "empty", "vue": "view",
}
TRADUCTION_POIDS = 0.6  # un mot traduit compte moins que le mot réellement tapé


@lru_cache(maxsize=1)
def _glossaire() -> dict[str, frozenset[str]]:
    return {tokenize(k)[0]: frozenset(tokenize(v)) for k, v in GLOSSAIRE.items() if tokenize(k)}


def ponderer(query: str) -> dict[str, float]:
    """Mots de la question (poids 1) et leurs équivalents anglais (poids réduit)."""
    weights = dict.fromkeys(tokenize(query), 1.0)
    glossary = _glossaire()
    for token in list(weights):
        # Formes conjuguées : « envoyée », « envoie » -> envoyer, si le radical ne désigne qu'une entrée.
        entry = glossary.get(token)
        if entry is None and len(token) >= 6:
            near = [v for k, v in glossary.items() if len(k) >= 6 and k[:-2] == token[: len(k) - 2]
                    and abs(len(k) - len(token)) <= 2]
            entry = near[0] if len(near) == 1 else None
        for translated in entry or ():
            weights.setdefault(translated, TRADUCTION_POIDS)
    return weights


class BM25:
    def __init__(self, docs: list[Document]) -> None:
        self.docs = docs
        self._postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self._lengths: list[int] = []
        for i, doc in enumerate(docs):
            counts = Counter(tokenize(doc.page_content))
            # Le chunk qui définit une fonction, ou le fichier qui porte ce nom, passe devant ceux qui la citent.
            for token in tokenize(f"{doc.metadata.get('symbols', '')} {doc.metadata['source']}"):
                counts[token] += 1
            self._lengths.append(sum(counts.values()))
            for token, count in counts.items():
                self._postings[token].append((i, count))
        self._average = (sum(self._lengths) / len(docs) if docs else 0) or 1

    def search(self, query: str, k: int) -> list[Document]:
        scores: dict[int, float] = defaultdict(float)
        for token, weight in ponderer(query).items():
            postings = self._postings.get(token, [])
            idf = math.log(1 + (len(self.docs) - len(postings) + 0.5) / (len(postings) + 0.5))
            for i, count in postings:
                norm = K1 * (1 - B + B * self._lengths[i] / self._average)
                scores[i] += weight * idf * count * (K1 + 1) / (count + norm)
        return [self.docs[i] for i in sorted(scores, key=lambda i: (-scores[i], i))[:k]]


def fuse(
    rankings: Iterable[list[Document]], k: int, max_per_file: int = MAX_PER_FILE, secondary_weight: float = 1.0
) -> list[Document]:
    """RRF : seul le rang compte, donc aucun besoin de comparer un score BM25 à une distance cosinus."""
    scores: dict[str, float] = defaultdict(float)
    by_id: dict[str, Document] = {}
    for ranking in rankings:
        for rank, doc in enumerate(ranking, start=1):
            key = doc.metadata["chunk_id"]
            weight = secondary_weight if is_secondary(doc.metadata["source"]) else 1.0
            scores[key] += weight / (RRF_K + rank)
            by_id.setdefault(key, doc)
    picked: list[Document] = []
    per_file: Counter[str] = Counter()
    for key in sorted(scores, key=lambda x: -scores[x]):
        source = by_id[key].metadata["source"]
        if per_file[source] < max_per_file:
            per_file[source] += 1
            picked.append(by_id[key])
        if len(picked) == k:
            break
    return picked


_cache: OrderedDict[Hashable, BM25] = OrderedDict()
_cache_lock = threading.Lock()


def _documents_from_files(repo_root: Path, settings: Settings) -> list[Document]:
    docs = [
        doc
        for source in iter_source_files(repo_root, settings.max_file_bytes, settings.exclude_patterns)
        if not is_env_file(source.path)
        for doc in indexer.split_source(source, settings)
    ]
    if not docs:
        raise IngestionError(f"Aucun fichier source supporté dans {repo_root}")
    return docs


def _documents_from_store(store) -> list[Document]:
    raw = store.get(include=["documents", "metadatas"])
    return [Document(page_content=t, metadata=m) for t, m in zip(raw["documents"], raw["metadatas"], strict=True)]


def _bm25(repo_root: Path, settings: Settings, store=None) -> BM25:
    key = (settings.retrieval_mode == "bm25", indexer.collection_name_for(repo_root, settings), indexer.generation(),
           settings.exclude_patterns)
    with _cache_lock:
        if key in _cache:
            _cache.move_to_end(key)
            return _cache[key]
    index = BM25(_documents_from_store(store) if store is not None else _documents_from_files(repo_root, settings))
    with _cache_lock:
        _cache[key] = index
        while len(_cache) > MAX_CACHED_INDEXES:
            _cache.popitem(last=False)
    return index


def forget(repo_root: Path, settings: Settings) -> None:
    """À appeler quand les fichiers d'un dépôt changent sans réindexation (mode bm25)."""
    name = indexer.collection_name_for(repo_root, settings)
    with _cache_lock:
        for key in [k for k in _cache if k[1] == name]:
            del _cache[key]


@lru_cache(maxsize=1)
def _load_reranker(model: str):
    from sentence_transformers import CrossEncoder

    return CrossEncoder(model, device="cpu", max_length=512)


def rerank(query: str, docs: list[Document], settings: Settings) -> list[Document]:
    """Relit chaque finaliste avec la question : plus précis que des vecteurs, mais plus lent."""
    if not settings.rerank_model or len(docs) < 2:
        return docs
    try:
        scores = _load_reranker(settings.rerank_model).predict([(query, d.page_content) for d in docs])
    except Exception as exc:  # modèle absent ou téléchargement impossible : l'ordre d'origine reste utilisable
        logger.warning("Reranker indisponible (%s) : %s", settings.rerank_model, exc)
        return docs
    return [doc for _, doc in sorted(zip(scores, docs, strict=True), key=lambda pair: -float(pair[0]))]


def search(repo_root: Path, query: str, settings: Settings) -> list[Document]:
    finalists = settings.top_k * 3 if settings.rerank_model else settings.top_k
    return rerank(query, _candidates(repo_root, query, settings, finalists), settings)[: settings.top_k]


def _candidates(repo_root: Path, query: str, settings: Settings, k: int) -> list[Document]:
    wide = max(k, settings.top_k * CANDIDATES_FACTOR)
    secondary = 1.0 if _ASKS_SECONDARY & set(tokenize(query)) else SECONDARY_WEIGHT
    if settings.retrieval_mode == "bm25":
        return fuse([_bm25(repo_root, settings).search(query, wide)], k, secondary_weight=secondary)
    store = indexer.load_index(repo_root, settings)
    if settings.retrieval_mode == "vector":  # comportement d'origine, gardé comme référence de comparaison
        return store.max_marginal_relevance_search(query, k=k, fetch_k=wide)
    rankings = [_bm25(repo_root, settings, store).search(query, wide), store.similarity_search(query, k=wide)]
    return fuse(rankings, k, secondary_weight=secondary)

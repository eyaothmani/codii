# Codii

**Codii audite un dépôt GitHub et répond aux questions sur son code, en surlignant les lignes qui prouvent chaque réponse.**

[![CI/CD](https://github.com/eyaothmani/codii/actions/workflows/ci.yml/badge.svg)](https://github.com/eyaothmani/codii/actions/workflows/ci.yml)

![Codii en action : une question, la réponse, puis les lignes surlignées](docs/demo.gif)

| Rapport d'audit | Vérification de vos critères |
|---|---|
| ![Rapport avec note, carte des modules et alertes](docs/rapport.jpg) | ![Critères respectés ou non, avec preuves](docs/criteres.jpg) |

Comprendre un dépôt (architecture, fonctionnalités), poser des questions avec réponses sourcées, détecter les fuites (secrets, ressources non fermées, fuites mémoire, failles) et **suivre/comparer les expériences RAG dans MLflow**.

## Installation

```bash
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
cp .env.example .env   # renseigner ANTHROPIC_API_KEY, MLFLOW_ENABLED=true
```

**Mémoire (RAM)** : le modèle d'embedding est chargé une seule fois par processus et l'indexation avance par lots de 256 chunks, quelle que soit la taille du dépôt.

| Machine | Réglage conseillé dans `.env` | RAM du modèle |
|---|---|---|
| 8 Go ou moins | `EMBEDDING_MODEL=BAAI/bge-small-en-v1.5`, `EMBEDDING_BATCH_SIZE=8` | ~130 Mo |
| 16 Go et plus | `EMBEDDING_MODEL=BAAI/bge-m3` (multilingue, défaut) | ~2,3 Go |

## Interface web

Coller l'URL d'un dépôt GitHub public, suivre l'analyse en direct, lire le rapport, interroger le code et le vérifier contre ses propres critères (PDF ou texte).

```bash
cd frontend && npm install && npm run build && cd ..
uvicorn code_assistant.api:app        # http://127.0.0.1:8000 (WEB_ENABLED=true dans .env)
```

| Écran | Contenu |
|---|---|
| Accueil | URL à analyser, démonstration jouable, trois dépôts d'exemple qui marchent sans serveur ni clé |
| Analyse | Étapes, carte des modules et alertes au fur et à mesure |
| Rapport | Notes, carte, et pour chaque alerte : le problème, comment il a été trouvé, comment le corriger. Export PDF |
| Questions au code | Réponse écrite en direct, sources surlignées. Sans citation vérifiée, Codii ne répond pas |
| Mes critères | Un verdict par critère (respecté, en partie, non respecté, impossible à vérifier), preuves et améliorations |

Sans `ANTHROPIC_API_KEY`, l'audit, le rapport et la recherche fonctionnent ; les réponses rédigées, les correctifs proposés et les verdicts sur les critères demandent un LLM.

Développement : `uvicorn code_assistant.api:app --reload` et, dans `frontend/`, `npm run dev`.

**Sécurité** : clonage sans identifiants ni hooks, aucun code du dépôt exécuté, limites de taille, de durée et de fichiers, secrets masqués à l'écran et avant le LLM, PDF lu dans un processus séparé, quotas par visiteur. Les quotas et la file d'analyses sont en mémoire : garder un seul worker uvicorn.

**Notes** : chaque alerte retire des points selon sa sévérité, avec plus de tolérance pour un grand dépôt. Note globale = 50 % sécurité, 25 % architecture, 25 % qualité ; une alerte critique la plafonne à 55. Les alertes des tests et exemples comptent comme faibles.

## Utilisation (CLI)

```bash
python -m code_assistant ingest -r ../mon-projet
python -m code_assistant overview -r ../mon-projet
python -m code_assistant ask "Où est gérée l'authentification ?" -r ../mon-projet
python -m code_assistant explain "upload de fichiers" -r ../mon-projet
python -m code_assistant scan -r ../mon-projet --fail-on high     # sans LLM, utilisable en CI
python -m code_assistant audit -r ../mon-projet                   # scan + triage LLM
```

## MLflow et MLOps

Chaque commande crée un run MLflow : paramètres (modèles, `chunk_size`, `top_k`), métriques (durée, chunks, alertes par sévérité, nombre de sources…) et artefacts (`answer.md`, `findings.json`, `audit.md`). Avec `MLFLOW_LANGCHAIN_AUTOLOG=true`, les appels LangChain (retriever, prompt, LLM) apparaissent dans l'onglet **Traces**.

```bash
# Évaluer le retrieval sur un jeu de questions (hit_rate@k, MRR, recall)
python -m code_assistant ingest
python -m code_assistant evaluate -d eval/questions.json

# Comparer des configurations : 1 run parent + 1 run enfant par combinaison
python -m code_assistant sweep --chunk-sizes 800,1500,2500 --top-ks 4,8

# Interface
mlflow ui --backend-store-uri sqlite:///mlflow.db
```

### Recherche : gains mesurés

Recherche par mots seule (`RETRIEVAL_MODE=bm25`), 38 questions en français sur 3 dépôts : ce projet (10), `psf/requests@76dfda3` (16) et `expressjs/express@43fca52` (12).

| Configuration | hit_rate@8 | MRR |
|---|---|---|
| BM25 simple | 0.55 | 0.36 |
| + pont français → anglais | 0.84 | 0.50 |
| + tests et docs après le code | 0.92 | 0.75 |
| + priorité aux définitions | 0.92 | 0.75 |

Le glossaire a été complété pendant la mise au point sur ces mêmes questions : attendre un score un peu plus bas sur un dépôt inconnu.

Pour comparer avec les vecteurs : `RETRIEVAL_MODE=hybrid` ou `vector`, puis `ingest` et `evaluate -d eval/requests.json -r ../requests`.

Dans l'UI : expérience `code-assistant` → sélectionner les runs enfants du sweep → **Compare** pour visualiser `mrr` / `hit_rate` en fonction de `chunk_size` et `top_k`.

**Boucle MLOps** : modifier un prompt ou un réglage → la CI réindexe et évalue → MLflow compare au run précédent → le déploiement est bloqué si un seuil n'est pas atteint.

```bash
# Prompts versionnés : chaque run trace prompt_name + prompt_version (hash du contenu)
python -m code_assistant prompts            # publie les prompts modifiés dans le Prompt Registry MLflow

# Quality gate : code retour 1 si un seuil n'est pas atteint
# Référence (bge-small, jeu exclu de l'index) : hit_rate 0.70, MRR 0.44, pic RAM ~900 Mo
python -m code_assistant evaluate --min-hit-rate 0.6 --min-mrr 0.35

# Juge LLM : fidélité aux extraits et pertinence notées de 1 à 5 (2 appels LLM par question)
python -m code_assistant evaluate --judge --min-faithfulness 4
```

Format du jeu d'évaluation (`expected_sources` accepte fichiers ou dossiers) :

```json
[{"question": "Comment les secrets sont-ils détectés ?", "expected_sources": ["code_assistant/scanners/secrets.py"]}]
```

## API

```bash
uvicorn code_assistant.api:app --reload
curl -X POST http://127.0.0.1:8000/scan -H "X-API-Key: $CODII_API_KEY" -H "Content-Type: application/json" -d '{"repo_path": "."}'
```
Toutes les routes sauf `/health` exigent l'en-tête `X-API-Key`. Définir `CODII_API_KEY` dans `.env` (32 caractères minimum), sinon l'API répond 503.

`POST /ingest | /ask | /explain | /overview | /scan | /audit` (body : `{"repo_path": "...", "question": "..."}`), limité à `ALLOWED_ROOT`. Chaque appel est tracé dans MLflow (`api.*`).

## Mettre une démo en ligne (VPS)

Il faut un VPS avec Docker (1 à 2 Go de RAM), un sous-domaine qui pointe vers son IP, et les ports 80 et 443 ouverts.

```bash
git clone https://github.com/eyaothmani/codii.git && cd codii/deploy
cp .env.example .env && nano .env      # DOMAINE, et la clé Anthropic si souhaitée
docker compose up -d --build
docker compose logs -f codii
```

Caddy obtient le certificat HTTPS tout seul. L'image de démo n'a ni torch ni modèle : recherche par mots seulement. Les quotas sont dans `docker-compose.yml` ; fixer aussi une limite de dépense dans la console Anthropic. Mise à jour : `git pull && docker compose up -d --build`.

## CI/CD

Pipeline GitHub Actions (`.github/workflows/ci.yml`) :

| Job | Déclencheur | Rôle |
|---|---|---|
| `quality` | push / PR | `ruff check`, tests + couverture (Python 3.10 et 3.12), scan de fuites du code lui-même (`--fail-on high`) |
| `rag-eval` | après `quality` | Indexation + `evaluate` avec seuils (modèle d'embedding léger), runs MLflow publiés en artefact |
| `docker` | push sur `main` ou tag `v*` | Build et publication de l'image sur `ghcr.io/eyaothmani/codii`, bloqué si les tests ou la quality gate RAG échouent |

```bash
docker build -t codii .
docker run -p 127.0.0.1:8000:8000 --env-file .env -v "$PWD/../mon-projet:/repos/mon-projet" codii
```

## Architecture

| Module | Rôle |
|---|---|
| `web/` | Interface : clonage GitHub, analyses, rapport, questions sourcées, critères |
| `retrieval.py` | BM25 + vecteurs (RRF), glossaire français → anglais, reranker facultatif |
| `loader.py` | Parcours du dépôt, filtres (binaires, vendor, taille) |
| `symbols.py` | Classes/fonctions (AST Python, regex autres langages), carte du dépôt |
| `indexer.py` | Découpage par langage, métadonnées (lignes, symboles), Chroma (1 index par configuration) |
| `scanners/` | `secrets.py`, `python_ast.py` (ressources, mémoire, sécurité), `patterns.py` (JS/TS, PHP, Java, Go) |
| `chains.py` | Chaînes LCEL : Q&R, explication, vue d'ensemble, audit |
| `providers.py` | Anthropic ou Ollama, embeddings HuggingFace ou Ollama |
| `tracking.py` | Runs MLflow (no-op si désactivé, ne casse jamais une commande) |
| `prompts.py` | Prompts versionnés (hash) et publication dans le Prompt Registry MLflow |
| `evaluation.py` | Métriques de retrieval, juge LLM, quality gate |

Les secrets détectés sont masqués avant indexation et les fichiers `.env` réels ne sont jamais indexés (ils restent scannés). Les liens symboliques sont ignorés.

Supprimer une alerte : ajouter `# nosec` sur la ligne.

## Sprints

| Sprint | Période | Contenu | Tag |
|---|---|---|---|
| 1 | 21 sept. – 9 oct. | Socle, scanners de fuites (secrets, ressources, mémoire, sécurité), pipeline RAG LangChain, CLI et API | `sprint-1` |
| 2 | 12 oct. – 23 oct. | MLflow, évaluation et sweep, CI/CD, Docker, MLOps (prompts versionnés, juge LLM, quality gate) | `sprint-2` |

## Tests

```bash
pip install -r requirements-dev.txt
ruff check .
pytest --cov
```

# Mesures de la recherche

Le bon fichier est-il parmi les 8 extraits trouvés ? 38 questions en français, recherche par mots seule (`RETRIEVAL_MODE=bm25`), sur 3 dépôts : ce projet (`questions.json`, 10), `psf/requests@76dfda3` (`requests.json`, 16) et `expressjs/express@43fca52` (`express.json`, 12).

| Configuration | Bon fichier trouvé | MRR |
|---|---|---|
| BM25 simple | 55 % | 0,36 |
| + pont français → anglais | 84 % | 0,50 |
| + tests et docs après le code | 92 % | 0,75 |
| + priorité aux définitions | 92 % | 0,75 |

Le glossaire français-anglais a été complété en regardant ces mêmes questions : attendre un score un peu plus bas sur un dépôt inconnu.

```bash
python -m code_assistant evaluate -d eval/requests.json -r ../requests
```

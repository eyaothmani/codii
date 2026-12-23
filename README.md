# Codii

**Codii audite un dépôt GitHub et répond aux questions sur son code, en surlignant les lignes qui prouvent chaque réponse.**

[![Voir la démo en vidéo](docs/demo.jpg)](docs/demo.mp4)

*Cliquez sur l'image pour voir la vidéo. Dépôts de démonstration ; réponses du chat et verdicts préparés pour la vidéo.*

Collez l'adresse d'un dépôt public. Codii l'analyse et vous donne :

- **Un rapport d'audit** : une note, la carte des modules et les défauts de sécurité, d'architecture et de qualité. Pour chacun : le problème, comment il a été trouvé et comment le corriger.
- **Des réponses sur le code** : chaque réponse cite les lignes exactes. Sans preuve, Codii ne répond pas.
- **La vérification de vos critères** : déposez un cahier des charges en PDF, Codii dit ce qui est respecté, ce qui ne l'est pas et quoi améliorer.

Construit avec FastAPI, LangChain, Chroma et React.

## Installation

Il faut Python 3.10 ou plus, Node.js 22 et Git.

```bash
git clone https://github.com/eyaothmani/codii.git
cd codii

python -m venv .venv
.venv\Scripts\activate            # Linux et macOS : source .venv/bin/activate
pip install --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt

cd frontend
npm install
npm run build
cd ..

copy .env.example .env            # Linux et macOS : cp .env.example .env
uvicorn code_assistant.api:app
```

Ouvrez http://127.0.0.1:8000.

Pour les réponses rédigées, les correctifs proposés et la vérification des critères, créez une clé Gemini gratuite sur https://aistudio.google.com/apikey et ajoutez-la dans `.env` : `GEMINI_API_KEY=...`. Anthropic et Ollama fonctionnent aussi. Sans clé, l'audit et la recherche dans le code restent disponibles.

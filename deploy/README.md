# Mettre Codii en ligne

Il faut un VPS avec Docker (1 à 2 Go de RAM), un sous-domaine qui pointe vers son adresse IP, et les ports 80 et 443 ouverts.

```bash
git clone https://github.com/eyaothmani/codii.git
cd codii/deploy
cp .env.example .env
nano .env                         # DOMAINE, et la clé Anthropic si souhaitée
docker compose up -d --build
docker compose logs -f codii
```

Caddy obtient le certificat HTTPS tout seul. Les quotas par visiteur sont dans `docker-compose.yml`.

Mise à jour : `git pull && docker compose up -d --build`.

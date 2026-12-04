# FinSight — Déploiement

## 1. Développement local

```bash
cp .env.example .env
printf 'JWT_SECRET_KEY=%s\n' "$(openssl rand -hex 32)" >> .env
docker compose up --build          # API :8000 + Mongo :27017 (local uniquement)
cd mobile && npm install && npx expo start
```

Tests : `make test-mongo test-backend test-mobile` (voir `docs/TESTING.md`).

## 2. Production (docker compose)

### Checklist préalable

- [ ] `JWT_SECRET_KEY` : 32+ caractères aléatoires (`openssl rand -hex 32`), unique par environnement, jamais commité.
- [ ] `APP_ENV=production` (debug et Swagger désactivés).
- [ ] `FORCE_HTTPS=true` et service **derrière un reverse proxy TLS** (HSTS activé par Talisman).
- [ ] `TRUST_PROXY=true` (seulement derrière le proxy) pour que limites de débit et audit voient les vraies IP.
- [ ] `CORS_ORIGINS` : liste explicite des origines autorisées (jamais `*`).
- [ ] `RATELIMIT_STORAGE_URI=redis://…` dès que l'API tourne en **plusieurs** instances (le stockage mémoire est mono-instance).
- [ ] MongoDB : liaison réseau interne uniquement, authentification activée, sauvegardes planifiées (`mongodump`).
- [ ] Secrets du proxy : certificat TLS valide, redirection 80 → 443, `X-Forwarded-For` transmis.

### Exemple de variables

```env
APP_ENV=production
JWT_SECRET_KEY=<64 hex>
MONGO_URI=mongodb://finsight:<motdepasse>@mongo:27017/finsight
MONGO_DB_NAME=finsight
FORCE_HTTPS=true
TRUST_PROXY=true
CORS_ORIGINS=https://app.finsight.tn
RATELIMIT_STORAGE_URI=redis://redis:6379
ENABLE_SWAGGER=false
```

### Premier administrateur

Aucune endpoint ne crée le premier admin (choix de sécurité) — une opération base de données unique :

```bash
docker compose exec mongo mongosh finsight --eval \
  'db.users.updateOne({email: "admin@exemple.tn"}, {$set: {role: "admin"}})'
```

(Le compte doit d'abord être créé depuis l'app ; il a par défaut le rôle `user`.)

### Exemple de reverse proxy (nginx)

```nginx
server {
  listen 443 ssl http2;
  server_name app.finsight.tn;
  ssl_certificate     /etc/letsencrypt/live/app.finsight.tn/fullchain.pem;
  ssl_certificate_key /etc/letsencrypt/live/app.finsight.tn/privkey.pem;

  location / {
    proxy_pass http://api:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto https;
  }
}
server {
  listen 80;
  server_name app.finsight.tn;
  return 301 https://$host$request_uri;
}
```

## 3. Mobile

- Développement : `extra.apiUrl` dans `mobile/app.json` (LAN IP, ou `10.0.2.2` pour l'émulateur Android).
- Production : **HTTPS obligatoire** (les builds refusent le HTTP clair) — `expo prebuild` / EAS Build pour les binaires distribués.

## 4. Exploitation

| Sujet | Commandes / notes |
| --- | --- |
| Logs | `docker compose logs -f api` (niveau INFO en production) |
| Santé | `GET /api/v1/health` (sonde sans auth) |
| Audit | console admin (`/api/v1/admin/audit`) — rétention indicative `AUDIT_RETENTION_DAYS` (365 par défaut) |
| Sauvegardes | `mongodump --db finsight` + GridFS (`fs.files`/`fs.chunks`) ; restaurer sur la même version du schéma |
| Montée de version | les validateurs/index s'appliquent au démarrage (`ensure_schema`, idempotent) — aucune migration manuelle |
| Limites connues | rate limit mémoire mono-instance ; curseur sync à la milliseconde (au-moins-une-fois) ; pas de tombstones de suppression pour le hors-ligne (voir `docs/THREAT_MODEL.md`) |

## 5. Scalabilité

- L'API est **sans état** : répliquez le conteneur derrière le proxy (avec Redis pour les compteurs de débit).
- MongoDB : réplica set recommandé ; les index métier couvrent les requêtes par utilisateur.
- Le ML (Naive Bayes par utilisateur) reste borné : 2 000 échantillons max, entraînement à la demande, aucune ressource partagée.

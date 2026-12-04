# FinSight — Sécurité

## Contrôles implémentés

### Authentification & sessions

- Mots de passe **argon2id** (t=3, m=64 MiB en production ; paramètres test rapides surchargeables). Politique NIST SP 800-63B : ≥ 12 caractères, liste de mots de passe courants refusée, aucune règle de composition.
- Access token 15 min ; refresh token 7 jours, **haché SHA-256** en base, **rotation à chaque rafraîchissement**, famille révoquée au rejeu d'un jeton révoqué.
- Verrouillage progressif : 5 échecs ⇒ 15 min, doublement jusqu'à 24 h ; compteur remis à zéro après succès.
- Comptes désactivés (admin) : connexion 403 `account_disabled`, **tous les refresh tokens révoqués immédiatement**.

### Autorisation

- JWT → `user_id` ; chaque repository filtre `user_id` (anti-IDOR structurel) ; ressources d'autrui = 404 uniforme.
- Sprint 8 : `admin_required` vérifie le rôle **en base** à chaque requête (une rétrogradation prend effet immédiatement, même avec un access token encore valide) ; un admin ne peut ni changer son rôle ni se désactiver (409).

### Transport & réponses

- En-têtes via Flask-Talisman : CSP stricte (relâchée seulement pour le Swagger en développement), `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy`, HSTS en production (`FORCE_HTTPS=true`).
- Sprint 8 : `Cache-Control: no-store, max-age=0` + `Pragma: no-cache` sur **toute** réponse `/api/` (y compris enveloppes d'erreur) — les jetons et les données financières ne doivent jamais vivre dans un cache partagé. Les exports conservent leur politique `private, no-store` propre.
- CORS : allow-list explicite, jamais `*`, sans credentials.

### Entrées

- Validation Pydantic 2 sur **toutes** les charges (types, bornes, longueurs) ; identifiants ObjectId validés (422 `invalid_id`).
- Fichiers : type réel par magic bytes (JPEG/PNG/PDF), plafonds par fonctionnalité (documents 10 MiB, imports 2 MiB / 500 lignes, toute requête 16 MiB).
- Recherche admin : terme **échappé** regex (`re.escape`) — jamais interprété comme un motif.
- Sync hors ligne : lot ≤ 100 items, `client_id` contraint par pattern, chaque item revalidé par les mêmes services que le chemin en ligne (aucune règle contournée).

### Données & audit

- Montants `Decimal`/`Decimal128` exclusivement (jamais de float, jamais de binaire IEEE sur de l'argent).
- Journal d'audit : action, utilisateur, IP, user-agent, détails contextuels — **jamais** de mots de passe ni de jetons. Vue admin paginée en lecture seule.
- Mobile : jetons dans `expo-secure-store` (chiffrés par le système), jamais dans AsyncStorage.

### ML & notifications (Sprint 8)

- Modèle Naive Bayes entraîné **uniquement** sur l'historique de l'utilisateur concerné ; aucune donnée croisée entre comptes ; suggestions jamais persistées.
- Notifications scopées par utilisateur ; déduplication par index unique — pas de harcèlement d'alertes.

## Configuration de sécurité (variables)

| Variable | Effet | Production |
| --- | --- | --- |
| `JWT_SECRET_KEY` | Secret ≥ 32 caractères — **l'API refuse de démarrer** sans lui | obligatoire, `openssl rand -hex 32` |
| `FORCE_HTTPS` | HSTS + redirections TLS | `true` |
| `TRUST_PROXY` | Honore `X-Forwarded-For` (IP réelles pour limites/audit) | `true` derrière le reverse proxy |
| `CORS_ORIGINS` | Allow-list des origines | domaines du déploiement |
| `RATELIMIT_*` | Limites par IP | ajuster selon le trafic |
| `RATELIMIT_STORAGE_URI` | Stockage des compteurs (`memory://` par défaut) | Redis en multi-instances |

## Durcissement Sprint 8 (récapitulatif)

1. Garde admin vérifiée en base (perte d'accès immédiate à la rétrogradation/désactivation).
2. Cache `no-store` sur toutes les réponses API (succès + erreurs).
3. Console admin minimale par conception : lecture + rôle/activation, **pas** de suppression d'utilisateurs ni de consultation des données financières d'autrui.
4. Suite de tests dédiée (`test_security_headers.py`, `test_admin.py`, `test_sync.py`) — les garanties sont testées, pas seulement déclarées.

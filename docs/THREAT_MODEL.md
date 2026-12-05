# FinSight — Modèle de menaces

Périmètre : API Flask publique (reverse proxy TLS en production), application mobile Expo, MongoDB (accès réseau interne uniquement), données personnelles financières (RIPD sensible — lois tunisiennes 2004-63 / 2017-58 sur la protection des données et le PST).

## Cadre STRIDE (résumé par contrôle)

| Menace | Scénario | Contrôle | Localisation |
| --- | --- | --- | --- |
| **S**poofing | Vol de jeton / mot de passe | Argon2id (NIST 800-63B), access 15 min, refresh 7 j **haché** + rotation à chaque usage, rejeu d'un refresh révoqué ⇒ révocation de toute la famille | `core/passwords.py`, `core/tokens.py`, `services/auth_service.py` |
| **S**poofing | Bourrage d'identifiants | Limitation de débit login 10/min/IP + verrouillage progressif (15 min → 24 h) | `constants.AUTH_RATE_LIMITS`, `auth_service` |
| **T**ampering | Falsification d'un montant | `Decimal` → `Decimal128` (3 décimales), jamais de float ; validateurs JSON Schema par collection | `core/money.py`, `db/schema.py` |
| **T**ampering | Fichier renommé (polyglotte exécutable) | Type décidé par magic bytes (JPEG/PNG/PDF uniquement), plafond 10 MiB | `core/files.py`, `services/documents_service.py` |
| **R**epudiation | Nier une action | Journal d'audit horodaté (action, user, IP, UA) ; aucune donnée sensible ; vue admin immuable (lecture seule) | `services/audit_service.py`, `api/v1/admin.py` |
| **I**nformation disclosure | IDOR entre comptes | Chaque requête filtre `user_id` ; ressources d'autrui = 404 uniforme (pas de fuite d'existence) | tous les repositories (`*_for_user`) |
| **I**nformation disclosure | Fuite via caches intermédiaires | `Cache-Control: no-store` sur toutes les réponses `/api/` (succès **et** erreurs) | `core/security.py` |
| **I**nformation disclosure | Réponses d'erreur bavardes | Enveloppe uniforme, jamais de stack trace, codes machines stables | `core/errors.py` |
| **D**enial of service | Saturation | Limite globale 300 req/h/IP, limites auth dédiées, `MAX_CONTENT_LENGTH` 16 MiB, lots sync ≤ 100, imports ≤ 500 lignes / 2 MiB, suggestions ML bornées (60 jetons/texte, 2 000 échantillons) | config + services |
| **E**levation of privilege | Devenir admin | Rôle vérifié **en base** à chaque requête admin (`admin_required`) — pas de confiance aveugle au claim JWT ; premier admin = opération base de données délibérée ; auto-modification interdite (409) | `core/guards.py`, `services/admin_service.py` |

## Risques résiduels acceptés

| Risque | Décision |
| --- | --- |
| Curseur sync à la milliseconde : une mutation survenue dans la même milliseconde que le pull peut être re-délivrée (jamais perdue) | Accepté : sémantique *au-moins-une-fois*, le client réconcilie par id |
| Suppressions distantes non notifiées au hors-ligne (pas de tombstones) | Accepté en v1 : l'item disparaît au pull suivant ; documenté dans `docs/API.md` |
| Catalogue agences = données de démonstration | Affiché comme tel dans l'UI mobile et l'API ; remplacer la collection suffit pour un vrai réseau |
| OCR et ML exécutés en local, sans garantie de modèle partagé | Par conception : aucune donnée financière ne quitte le périmètre de l'utilisateur |
| Rate limiting en mémoire (mono-instance) | Documenté dans DEPLOYMENT.md : passer `RATELIMIT_STORAGE_URI` sur Redis en multi-instances |

## Tests de sécurité (extraits de la suite pytest)

- `test_config_security.py` — refus de démarrage sans secret ≥ 32, CORS jamais `*`.
- `test_auth_login.py` / `test_auth_register.py` — politique mots de passe, verrouillage.
- `test_refresh_rotation.py` — rotation, rejeu ⇒ révocation de famille.
- `test_rate_limit.py` — limites login/register activées à la demande.
- `test_errors_audit.py` — enveloppe d'erreurs, journalisation.
- `test_security_headers.py` (Sprint 8) — CSP/XFO/XCTO via Talisman + `no-store` sur succès **et** erreurs `/api/`.
- `test_admin.py` (Sprint 8) — garde 403/401, perte d'accès immédiate après rétrogradation, interdiction d'auto-modification, révocation des sessions à la désactivation.
- `test_sync.py` (Sprint 8) — idempotence create, isolation par utilisateur, plafonds de lot.

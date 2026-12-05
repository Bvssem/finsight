# FinSight — Architecture

## Vue d'ensemble

```
┌────────────────────────────┐        HTTPS/JSON         ┌──────────────────────────┐
│  Mobile (Expo SDK 58)      │  ───────────────────────► │  API Flask (Python 3.12) │
│  React Native 0.88 + TS    │   Bearer JWT (15 min)     │  factory + blueprints    │
│  Zustand + TanStack Query  │ ◄───────────────────────  │  Pydantic 2              │
│  SQLite outbox (hors ligne)│      refresh rotation     │  flask-jwt-extended      │
└────────────────────────────┘                           └────────────┬─────────────┘
                                                                      │ PyMongo
                                                              ┌───────▼────────┐
                                                              │ MongoDB 7      │
                                                              │ validateurs    │
                                                              │ JSON Schema    │
                                                              │ + GridFS       │
                                                              └────────────────┘
```

## Couches backend (`backend/app/`)

| Couche | Répertoire | Règles |
| --- | --- | --- |
| Routes | `api/v1/` | Valident les entrées (Pydantic), extraient `user_id` du JWT, ne contiennent aucune règle métier. Doc Swagger dans les docstrings. |
| Services | `services/` | Toute la logique métier : règles TND (3 décimales, jamais de float), IDOR (chaque requête filtrée par `user_id`), audit. |
| Repositories | `repositories/` | Accès Mongo uniquement ; requêtes toujours scopées par `user_id` ; aucun montant converti en float. |
| Schéma | `db/schema.py` | Validateurs JSON Schema + index par collection, appliqués au démarrage (`ensure_schema`, idempotent). |
| Core | `core/` | Erreurs (enveloppe uniforme), mots de passe (argon2id), jetons, argent, gardes (`admin_required`), sécurité HTTP. |

Composition : `api/dependencies.py` construit chaque service avec ses repositories liés à la base de l'application courante (`app.extensions["mongo"]`) — pas de globals, les tests isolent chaque instance d'app.

## Modules fonctionnels (Sprint → modules)

| Sprint | Modules | Points clés |
| --- | --- | --- |
| 1–2 | Auth, utilisateurs, entités, comptes, catégories | JWT + rotation refresh, verrouillage progressif, audit ; seed des catégories FR. |
| 3 | Transactions, budgets, statistiques | Decimal128 TND ; agrégations Mongo ; états de budget ok/warning/exceeded. |
| 4 | Imports CSV/Excel + rollback | Tout-ou-rien ; historique ; alias FR des colonnes. |
| 5 | Banque (sandbox), documents GridFS | Interface fournisseur ; sync idempotente par `external_id` ; sniffing magic-bytes. |
| 6 | OCR reçus, rapports | Tesseract local ; rapprochement montant/date ; exports XLSX/PDF. |
| 7 | Comptabilité | Journal en partie double, plan comptable FR, bilan/résultat/TVA, actifs amortis. |
| 8 | ML, notifications, agences, sync hors ligne, admin | Naive Bayes par utilisateur ; alertes de budget dédupliquées ; catalogue démo ; outbox idempotent ; console d'administration. |

## ML — catégorisation intelligente (Sprint 8)

`app/ml/categorizer.py` : classifieur Naive Bayes multinomial **sans dépendance**, en espace log, lissage de Laplace. Entraîné à la demande sur les 2 000 transactions les plus récentes de l'utilisateur (note → catégorie). Aucun partage inter-utilisateurs ; suggestions jamais persistées ; catégories supprimées exclues des résultats.

## Notifications (Sprint 8)

Évaluation déclenchée par les routes transactions/budgets après chaque mutation réussie (l'échec d'évaluation n'échoue jamais la mutation). Déduplication par index unique `(user_id, dedupe_key)` = un seul envoi par `(budget, mois, niveau)` — y compris sous concurrence.

## Synchronisation hors ligne (Sprint 8)

- Mobile : outbox SQLite (`mobile/src/offline/`) ; vidange au premier plan (AppState) via `POST /sync/push`.
- Serveur : idempotence par `client_uuid` unique partiel (`partialFilterExpression`) ; résultats par item (`applied`/`duplicate`/`noop`/`error`) ; pull incrémental par curseur `updated_at` (ISO 8601, arrondi à la milliseconde — sémantique au-moins-une-fois).

## Collections MongoDB

`users`, `refresh_tokens`, `audit_logs`, `categories`, `transactions`, `budgets`, `entities`, `accounts`, `imports`, `bank_links`, `ledger_accounts`, `journal_entries`, `assets`, `notifications`, `notification_settings`, `branches` + GridFS (`fs.files`/`fs.chunks`).

Chaque collection : validateur JSON Schema (niveau `moderate`), index métier, index uniques par utilisateur (`ux_*`) pour l'anti-IDOR et la déduplication.

## Décisions d'architecture notables

1. **Argent = `Decimal` + `Decimal128`** de bout en bout (jamais de float) ; format fil `"125.500"`.
2. **IDOR uniforme** : toute lecture/écriture filtre `user_id` ; les ressources d'autrui répondent 404 (pas de fuite d'existence).
3. **Erreurs uniformes** : `{"error": {"code", "message", "details"?}}`, codes machines stables traduits côté mobile.
4. **Audit avant tout** : actions sensibles journalisées (jamais de credentials), vue admin paginée.
5. **Index unique partiel pour `client_uuid`** : un index composé *sparse* indexerait aussi les documents sans champ (`user_id` toujours présent) et rejetterait la 2e transaction normale — le filtre partiel `$type: "string"` est la seule forme correcte ici.

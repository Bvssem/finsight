# FinSight — Référence API (v1)

Base : `/api/v1` · Auth : `Authorization: Bearer <access_token>` · Erreurs : `{"error": {"code", "message", "details"?}}` · Montants : chaînes TND à 3 décimales (`"125.500"`).

Swagger UI (développement uniquement) : `http://localhost:8000/apidocs`.

## Santé

| Méthode | Route | Auth | Description |
| --- | --- | --- | --- |
| GET | `/health` | — | Sonde de vie. |

## Authentification

| Méthode | Route | Auth | Description |
| --- | --- | --- | --- |
| POST | `/auth/register` | — | Création de compte (rôle toujours `user`). |
| POST | `/auth/login` | — | Connexion (verrouillage progressif). |
| POST | `/auth/refresh` | refresh | Rotation du refresh token. |
| POST | `/auth/logout` | access | Révoque la session courante. |
| POST | `/auth/logout-all` | access | Révoque toutes les sessions. |
| GET | `/auth/me` | access | Profil courant. |

## Utilisateurs, entités, comptes, catégories

| Méthode | Route | Description |
| --- | --- | --- |
| PATCH | `/users/me` | Renommer. |
| PUT | `/users/me/password` | Changer le mot de passe (rotation + révocation des autres sessions). |
| GET | `/users/me/export` | **Phase 2** — Export JSON complet des données (profil + 13 sections, montants 3 décimales, ids en chaînes, dates ISO-8601 ; métadonnées GridFS sans les binaires). Audité `data.export`. |
| POST | `/users/me/delete` | **Phase 2** — Suppression définitive du compte (corps `{current_password}`, 403 `current_password_invalid` si faux). Cascade sur toutes les collections utilisateur + fichiers GridFS + sessions ; le journal d'audit est conservé (id seul, sans e-mail) ; l'e-mail redevient disponible. Audité `data.deletion`. |
| GET/POST/PATCH/DELETE | `/entities` | Entités personnel/professionnel. |
| GET/POST/PATCH/DELETE | `/accounts` | Comptes (cash/bank/card/savings), archivage. |
| GET/POST/PATCH/DELETE | `/categories` | Catégories income/expense (couleur, unicité par type). |

## Transactions, budgets, statistiques

| Méthode | Route | Description |
| --- | --- | --- |
| GET/POST | `/transactions` | Liste paginée/filtrée ; création (note ≤ 500). |
| GET/PATCH/DELETE | `/transactions/<id>` | Détail, modification partielle, suppression. |
| GET/POST | `/budgets` | Budgets du mois avec progression temps réel. |
| GET/PATCH/DELETE | `/budgets/<id>` | Plafond/seuil (catégorie et mois immuables). |
| GET | `/stats/summary` · `/stats/dashboard` | Totaux, séries mensuelles, répartition. |

## Imports & banque (Sprint 5, Phase 1)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/imports/upload` · `/imports/json` | CSV/Excel, tout-ou-rien, erreurs par ligne. |
| POST | `/imports/analyze` | Analyse à blanc (Phase 1) : valide les lignes et détecte les doublons sans rien importer. |
| GET | `/imports` · `/imports/<id>` | Historique, détail. |
| POST | `/imports/<id>/rollback` | Supprime les transactions de l'import. |
| GET | `/bank/providers` | Catalogue fournisseurs (sandbox). |
| GET/POST/DELETE | `/bank/links` · `/bank/links/<id>` | Liaisons de compte. |
| POST | `/bank/links/<id>/sync` | Sync (dédupliquée par `external_id`). |

**Détection de doublons (Phase 1).** Une ligne est un doublon si elle
répète la clé (compte, date, type, montant TND exact, catégorie) d'une ligne
antérieure du même fichier ou d'une transaction existante de l'utilisateur —
la note ne fait pas partie de la clé. Par défaut
`skip_duplicates=true` : les doublons sont ignorés et comptés dans
`counts.duplicates` (et `counts.skipped`) ; avec `skip_duplicates=false`
tout est importé, doublons compris. La synchronisation bancaire reste
dédupliquée par `external_id`.

## Documents & reçus (Sprint 5–6)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/documents` · `/documents/base64` | Archive GridFS (JPEG/PNG/PDF, sniffing magic-bytes). |
| GET | `/documents` · `/documents/<id>` · `/documents/<id>/content` | Liste, métadonnées, téléchargement. |
| DELETE | `/documents/<id>` | Suppression. |
| POST | `/receipts/<id>/scan` | OCR (Tesseract, local). |
| POST | `/receipts/<id>/attach` | Rapprochement à une transaction. |

## Rapports (Sprint 6)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/reports/monthly` | JSON (totaux, catégories, top). |
| GET | `/reports/monthly.pdf` | Export PDF. |

## Comptabilité (Sprint 7)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/accounting/ledger-accounts` | Plan comptable simplifié (PCG FR). |
| GET/POST | `/journal` | Écritures en partie double (débit = crédit, TVA 7/13/19). |
| GET | `/accounting/balance-sheet` · `/accounting/income-statement` | Bilan, résultat (mois/année). |
| GET | `/accounting/vat-summary` | Récapitulatif TVA trimestriel. |
| GET | `….xlsx` (bilan/résultat/TVA/journal) | Exports Excel. |
| GET/POST/DELETE | `/assets` · `/assets/<id>` | Actifs amortis (linéaire). |

## ML — suggestions (Sprint 8)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/ml/suggest?note=&type=&limit=` | Catégories suggérées (Naive Bayes par utilisateur, confiance softmax). `trained: false` si historique insuffisant (≥ 5 exemples requis). |

## Notifications (Sprint 8)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/notifications?unread_only=&limit=` | Boîte de réception + compteur non lus. |
| POST | `/notifications/<id>/read` | Marquer lu (idempotent). |
| POST | `/notifications/read-all` | Tout marquer lu. |
| GET/PUT | `/notifications/settings` | Préférences (`budget_alerts`, `weekly_report`). |

Alertes produites par le serveur : franchissement du seuil (warning) puis de la limite (exceeded) d'un budget du mois courant — un seul envoi par budget/mois/niveau.

## Agences & distributeurs (Sprint 8)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/branches?lat=&lng=&radius_km=&type=&provider=` | Points du catalogue **démo** (banque sandbox), distance haversine, tri par proximité (rayon ≤ 100 km). |
| GET | `/branches/providers` | Fournisseurs distincts + villes couvertes. |

## Synchronisation hors ligne (Sprint 8)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/sync/push` | Lot ≤ 100 mutations `{op: create|update|delete, client_id, transaction_id?, data?}`. Résultats par item : `applied` / `duplicate` (rejeu idempotent) / `noop` (suppression déjà effective) / `error` (enveloppe d'erreur de l'item). |
| GET | `/sync/pull?since=&page=&page_size=` | Page incrémentale ordonnée par `updated_at` croissant ; `server_time` = curseur suivant (ISO 8601, milliseconde). |

## Administration (Sprint 8 — rôle admin actif vérifié en base à chaque requête)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/admin/stats` | Compteurs plateforme (utilisateurs, transactions, budgets, imports, écritures, actifs, audit). |
| GET | `/admin/users?q=&page=` | Utilisateurs + nombre de transactions (recherche email/nom échappée). |
| POST | `/admin/users/<id>/role` | Promouvoir/rétrograder (jamais soi-même → 409 `self_modification_forbidden`). |
| POST | `/admin/users/<id>/disable` · `/enable` | Désactiver (révoque toutes les sessions) / réactiver. |
| DELETE | `/admin/users/<id>` | **Phase 2** — Suppression définitive d'un utilisateur et de toutes ses données (jamais soi-même → 409 ; 404 si inconnu). Même cascade que l'auto-suppression ; compteurs par collection dans la réponse. Audité `admin.user_deleted` avec `target_user_id`. |
| GET | `/admin/audit?action=&user_id=&page=` | Journal d'audit paginé (lecture seule). |

Bootstrap du premier admin : opération base de données unique, `db.users.updateOne({email: "…"}, {$set: {role: "admin"}})` — volontairement aucune endpoint « premier admin ».

## Codes d'erreur Sprint 8

| Code | HTTP | Contexte |
| --- | --- | --- |
| `self_modification_forbidden` | 409 | Un admin modifie son propre rôle/état. |
| `validation_error` | 422 | Charge invalide (lot sync vide/trop grand, note < 3 caractères, rayon > 100 km…). |

# FinSight — Référence API (v1)

Base : `/api/v1` · Auth : `Authorization: Bearer <access_token>` · Erreurs : `{"error": {"code", "message", "details"?}}` · Montants : chaînes TND à 3 décimales (`"125.500"`).

Swagger UI (développement uniquement) : `http://localhost:8000/apidocs`.
Routes vérifiées contre le `url_map` Flask le 2026-12-12 (Phase 6, puis Phase 7 — cash-flow — et l'ajout du `GET /receipts/<id>/scan` manquant).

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
| PATCH | `/users/me/password` | Changer le mot de passe (rotation + révocation des autres sessions). |
| GET | `/users/me/export` | **Phase 2** — Export JSON complet des données (profil + 14 sections dont `vat_settings`, montants 3 décimales, ids en chaînes, dates ISO-8601 ; métadonnées GridFS sans les binaires). Audité `data.export`. |
| POST | `/users/me/delete` | **Phase 2** — Suppression définitive du compte (corps `{current_password}`, 403 `current_password_invalid` si faux). Cascade sur toutes les collections utilisateur (y compris `vat_settings`, Phase 6) + fichiers GridFS + sessions ; le journal d'audit est conservé (id seul, sans e-mail) ; l'e-mail redevient disponible. Audité `data.deletion`. |
| GET/POST/PATCH/DELETE | `/entities` · `/entities/<id>` | Entités personnel/professionnel. |
| GET/POST/PATCH/DELETE | `/accounts` · `/accounts/<id>` | Comptes (cash/bank/card/savings), archivage. |
| GET/POST/PATCH/DELETE | `/categories` · `/categories/<id>` | Catégories income/expense (couleur, unicité par type). |

## Transactions, budgets, statistiques

| Méthode | Route | Description |
| --- | --- | --- |
| GET/POST | `/transactions` | Liste paginée/filtrée ; création (note ≤ 500). |
| GET/PATCH/DELETE | `/transactions/<id>` | Détail, modification partielle, suppression. |
| GET/POST | `/budgets` | Budgets du mois avec progression temps réel. |
| GET/PATCH/DELETE | `/budgets/<id>` | Plafond/seuil (catégorie et mois immuables). |
| GET | `/stats/summary` | Totaux, séries mensuelles, répartition. |

## Imports & banque (Sprint 5, Phase 1)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/imports` | CSV/Excel (multipart), tout-ou-rien, erreurs par ligne. |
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

## Documents & reçus (Sprint 5–6, Phase 3)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/documents` | Archive GridFS (multipart, JPEG/PNG/PDF, sniffing magic-bytes). |
| GET | `/documents` · `/documents/<id>` · `/documents/<id>/content` | Liste, métadonnées, téléchargement. |
| DELETE | `/documents/<id>` | Suppression. |
| POST | `/receipts/<id>/scan` | OCR (Tesseract, local) — Phase 3 : extraction TVA + score de confiance. |
| GET | `/receipts/<id>/scan` | Renvoie le **dernier scan stocké** sans relancer l'OCR (404 `not_found` si document inconnu ou jamais scanné ; suggestions de rapprochement recalculées à la volée, même enveloppe que le POST). |
| POST | `/receipts/<id>/attach` | Rapprochement à une transaction. |
| POST | `/receipts/<id>/draft` | **Phase 3** — Brouillon de dépense depuis le scan (montant/date/TVA, statut `pending`). |
| POST | `/receipts/<id>/draft/confirm` | **Phase 3** — Confirme le brouillon : crée la transaction liée (409 `receipt_draft_not_found` si perdu). |
| POST | `/receipts/<id>/draft/discard` | **Phase 3** — Abandonne le brouillon. |

## Rapports (Sprint 6)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/reports/expenses?month=` | Rapport mensuel de dépenses (JSON : totaux, catégories, top). |
| GET | `/reports/expenses.pdf?month=` | Export PDF (reportlab). |

## Comptabilité (Sprint 7 + Phase 6)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/accounting/accounts` | Plan comptable simplifié (PCG FR, 13 comptes, lecture seule). |
| POST | `/journal-entries` | Écriture en partie double (2–8 lignes, débit = crédit, exactement un côté positif par ligne). La TVA est validée contre **les taux configurés de l'utilisateur** (Phase 6). |
| GET | `/journal-entries?date_from=&date_to=&page=&page_size=` | Journal paginé, plus récent d'abord, comptes embarqués par ligne. |
| GET | `/journal-entries/<id>` | Détail d'une écriture. |
| POST | `/journal-entries/<id>/reverse` | **Phase 6 — Extourne** : ajoute l'écriture miroir (débit ↔ crédit, TVA conservée) liée dans les deux sens (`reversal_of` sur le miroir, `reversed_by` sur l'original). Corps optionnel `{date?, reference?, note?}` (défaut : aujourd'hui, `EXT-<id>`, « Extourne de l'écriture … »). Revendication atomique : 409 `journal_already_reversed` si déjà extournée, 409 `journal_is_reversal` sur une extourne. Audité `journal.reverse`. |
| GET | `/accounting/balance-sheet?month=` | Bilan à fin de mois (identité actif = passif vérifiée). |
| GET | `/accounting/income-statement?year=` | Compte de résultat annuel. |
| GET | `/accounting/vat?year=` | Récapitulatif TVA : bases/montants par taux **configuré ou historique** + grille trimestrielle. **TVA signée (Phase 6)** : une extourne déduit la TVA du trimestre de l'extourne (un trimestre peut être négatif). |
| GET | `/accounting/trial-balance?month=` | **Phase 6 — Balance générale** : tous les comptes du plan (lignes à zéro incluses), débits/crédits cumulés, contrôle `balanced` (total débits = total crédits). |
| GET | `/accounting/cash-flow?month=` | **Phase 7 — Flux de trésorerie** : flux nets mensuels des comptes de trésorerie (classe 5 : 531 Caisse, 532 Banques) sur les **6 derniers mois complets** avant le mois de référence (`month`, défaut : mois UTC courant), avec soldes d'ouverture/clôture par mois et totaux. Un virement interne entre deux comptes de trésorerie nette à zéro ; les écritures datées du mois de référence sont exclues de la fenêtre. `forecast` : prévision du mois de référence = **moyenne arithmétique** des six flux nets (`forecast.method = mean_last_6_complete_months`, libellé français inclus) — la méthode est énoncée dans la réponse, les exports et l'UI. |
| GET | `/accounting/vat/rates` | **Phase 6** — Les taux de TVA de l'utilisateur (défaut 7/13/19). |
| PUT | `/accounting/vat/rates` | **Phase 6** — Remplace les taux (corps `{rates}` : 1 à 8 taux entiers, 1–100, uniques ; 422 `vat_rates_invalid` sinon). Audité `vat_rates.update`. S'applique aux **nouvelles** écritures ; la déclaration continue d'afficher les taux historiques. |
| GET | `….xlsx` (`balance-sheet`, `income-statement`, `vat`, `trial-balance`, `cash-flow`) | Exports Excel (audités `accounting.export`, format xlsx). |
| GET | `….pdf` (`balance-sheet`, `income-statement`, `vat`, `cash-flow`) | **Phase 6/7** — Exports PDF imprimables (reportlab, libellés français ; audités `accounting.export`, format pdf). Le PDF de trésorerie énonce la méthode de prévision sur le document. |
| GET/POST/DELETE | `/assets` · `/assets/<id>` | Actifs amortis (linéaire). |

## ML — suggestions & analyse (Sprint 8, Phase 4)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/ml/suggest?note=&type=&limit=` | Catégories suggérées (Naive Bayes par utilisateur, confiance softmax). `trained: false` si historique insuffisant (≥ 5 exemples requis). |
| POST | `/ml/auto-label` | **Phase 4** — Étiquetage automatique des transactions sans catégorie (confiance ≥ 0,6 ; compteurs `labeled`/`skipped`). Audité `ml.auto_label`. |
| GET | `/ml/anomalies?days=` | **Phase 4** — Détection d'anomalies (médiane/MAD sur la fenêtre ; `is_anomaly` par transaction). |
| GET | `/ml/recommendations` | **Phase 4** — Recommandations déterministes (risque de dépassement, dépenses récurrentes, suggestions). |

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

## Codes d'erreur Sprint 8 + Phase 6

| Code | HTTP | Contexte |
| --- | --- | --- |
| `self_modification_forbidden` | 409 | Un admin modifie son propre rôle/état. |
| `validation_error` | 422 | Charge invalide (lot sync vide/trop grand, note < 3 caractères, rayon > 100 km…). |
| `journal_already_reversed` | 409 | **Phase 6** — L'écriture est déjà extournée (revendication atomique perdue). |
| `journal_is_reversal` | 409 | **Phase 6** — Une extourne ne peut pas être extournée. |
| `vat_rates_invalid` | 422 | **Phase 6** — Taux invalides (1 à 8 taux entiers, 1–100, uniques). |

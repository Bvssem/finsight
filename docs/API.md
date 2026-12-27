# FinSight — Référence API (v1)

Base : `/api/v1` · Auth : `Authorization: Bearer <access_token>` · Erreurs : `{"error": {"code", "message", "details"?}}` · Montants : chaînes TND à 3 décimales (`"125.500"`).

Swagger UI (développement uniquement) : `http://localhost:8000/apidocs`.
Routes vérifiées contre le `url_map` Flask le 2026-12-22 (Phase 7).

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
| GET | `/users/me/export` | **Phase 2** — Export JSON complet des données (profil + 15 sections dont `vat_settings` et `expense_reports`, montants 3 décimales, ids en chaînes, dates ISO-8601 ; métadonnées GridFS sans les binaires). Audité `data.export`. |
| POST | `/users/me/delete` | **Phase 2** — Suppression définitive du compte (corps `{current_password}`, 403 `current_password_invalid` si faux). Cascade sur toutes les collections utilisateur (y compris `vat_settings`, Phase 6, et `expense_reports`, Phase 7) + fichiers GridFS + sessions ; le journal d'audit est conservé (id seul, sans e-mail) ; l'e-mail redevient disponible. Audité `data.deletion`. |
| GET/POST/PATCH/DELETE | `/entities` · `/entities/<id>` | Entités personnel/professionnel. |
| GET/POST/PATCH/DELETE | `/accounts` · `/accounts/<id>` | Comptes (cash/bank/card/savings), archivage. |
| GET/POST | `/categories` | Catégories income/expense (couleur, unicité par type). |
| PATCH/DELETE | `/categories/<id>` | Modification, suppression (409 `category_in_use` si utilisée). |

## Transactions, budgets, statistiques

| Méthode | Route | Description |
| --- | --- | --- |
| GET/POST | `/transactions` | Liste paginée/filtrée (`type`, `category_id`, `account_id`, `date_from`/`date_to`, `scope` — **Task 9**) ; création (note ≤ 500, `scope` optionnel `personal`/`professional`). **Task 10** : `latitude`/`longitude` optionnels (tout-ou-rien, −90..90 et −180..180) et filtre `has_location`. **Task 11** : paramètre `q` (recherche sur la note, insensible à la casse et aux accents). |
| GET/PATCH/DELETE | `/transactions/<id>` | Détail, modification partielle (`""` efface la portée), suppression. |
| GET/POST | `/budgets` | Budgets du mois avec progression temps réel. |
| GET/PATCH/DELETE | `/budgets/<id>` | Plafond/seuil (catégorie et mois immuables). |
| GET | `/stats/summary` | Totaux, séries mensuelles, répartition. |

## Imports & banque (Sprint 5, Phase 1)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/imports` | CSV/Excel (multipart), tout-ou-rien, erreurs par ligne. Colonne optionnelle `scope`/`portée` (**Task 9**) : `personnel`/`perso`/`personal` ou `professionnel`/`pro`/`professional`, vide = sans portée. |
| POST | `/imports/analyze` | Analyse à blanc (Phase 1) : valide les lignes et détecte les doublons sans rien importer. |
| GET | `/imports` · `/imports/<id>` | Historique, détail. |
| POST | `/imports/<id>/rollback` | Supprime les transactions de l'import. |
| GET | `/bank/providers` | Catalogue fournisseurs (sandbox). |
| GET/POST | `/bank/links` | Liaisons de compte (liste, création). |
| DELETE | `/bank/links/<id>` | Suppression de la liaison. |
| POST | `/bank/links/<id>/sync` | Sync (dédupliquée par `external_id`). |

**Détection de doublons (Phase 1).** Une ligne est un doublon si elle
répète la clé (compte, date, type, montant TND exact, catégorie) d'une ligne
antérieure du même fichier ou d'une transaction existante de l'utilisateur —
la note ne fait pas partie de la clé. Par défaut
`skip_duplicates=true` : les doublons sont ignorés et comptés dans
`counts.duplicates` (et `counts.skipped`) ; avec `skip_duplicates=false`
tout est importé, doublons compris. La synchronisation bancaire reste
dédupliquée par `external_id`.

## Documents & reçus (Sprint 5–6, Phase 3, Tâche 11)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/documents` | Archive GridFS (multipart, JPEG/PNG/PDF, sniffing magic-bytes). |
| GET | `/documents` | **Tâche 11** — Liste paginée et filtrée : `q` (recherche insensible casse/accents sur le **nom de fichier et les étiquettes**), `tags` (séparés par virgules, un document doit porter TOUTES les étiquettes), `retention` (`true`/`false`), `transaction_id`, `page`/`page_size` (≤ 100). Enveloppe `{items, page, page_size, total, total_pages}`. |
| GET | `/documents/<id>` · `/documents/<id>/content` | Métadonnées, téléchargement. |
| PATCH | `/documents/<id>` | **Tâche 11** — Drapeau de rétention : corps `{retention: bool}` (requis, non nul). Poser la valeur courante est un no-op 200. Audité `document.retention_update`. |
| POST | `/documents/<id>/tags` | **Tâche 11** — Ajoute une étiquette (corps `{tag}` : 1–40 car., ≤ 20 étiquettes par document). Idempotent : ajouter une variante casse/accents d'une étiquette existante (« FACTURÉ » vs « Facture ») est un no-op qui renvoie le document. Audité `document.tag_add` (compteur seulement, jamais le texte). |
| DELETE | `/documents/<id>/tags/<tag>` | **Tâche 11** — Retire une étiquette (correspondance insensible casse/accents ; encoder les caractères spéciaux). 404 `document_tag_not_found` si absente. Audité `document.tag_remove`. |
| DELETE | `/documents/<id>` | Suppression. |
| POST | `/receipts/<id>/scan` | OCR (Tesseract, local) — Phase 3 : extraction TVA + score de confiance. |
| GET | `/receipts/<id>/scan` | Dernier scan stocké du reçu (résultat de l'OCR ci-dessus). |
| POST | `/receipts/<id>/attach` | Rapprochement à une transaction. |
| POST | `/receipts/<id>/draft` | **Phase 3** — Brouillon de dépense depuis le scan (montant/date/TVA, statut `pending`). |
| POST | `/receipts/<id>/draft/confirm` | **Phase 3** — Confirme le brouillon : crée la transaction liée (409 `receipt_draft_not_found` si perdu). |
| POST | `/receipts/<id>/draft/discard` | **Phase 3** — Abandonne le brouillon. |

## Rapports (Sprint 6)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/reports/expenses?month=` | Rapport mensuel de dépenses (JSON : totaux, catégories, top). |
| GET | `/reports/expenses.pdf?month=` | Export PDF (reportlab). |

## Notes de frais (Phase 7)

Collection `expense_reports` (schéma JSON + index, dont un index unique partiel qui garantit en base « une transaction n'appartient qu'à une seule note non rejetée »). Statuts : `draft → submitted → approved | rejected`, et `rejected → draft` (la modification d'une note rejetée la rouvre en brouillon). Édition/suppression uniquement en `draft` ; le total est recalculé côté serveur (Decimal128, 3 décimales) à la création, à la modification et à la soumission.

| Méthode | Route | Auth | Description |
| --- | --- | --- | --- |
| GET | `/expense-reports?page=&page_size=&status=` | access | Liste paginée de l'utilisateur (filtre `status` optionnel), plus récentes d'abord. |
| POST | `/expense-reports` | access | Création en `draft` : `{title, period?, transaction_ids}` (1 à 100 dépenses possédées par l'utilisateur, sans doublons). 422 `expense_report_transaction_invalid` (inconnue/étrangère/revenu), 409 `expense_report_transaction_in_use`. Audité `expense_report.create`. |
| GET | `/expense-reports/<id>` | access | Détail avec les transactions embarquées (une transaction supprimée après rejet apparaît comme `missing`). |
| PATCH | `/expense-reports/<id>` | access | Édition d'un brouillon (`{title?, period?, transaction_ids?}` — `period: null` efface le libellé). Sur une note **rejetée** : rouverture en brouillon (la liste entière est revalidée et re-claimée). 409 `expense_report_not_draft` sur une note soumise/approuvée. Audité `expense_report.update`. |
| DELETE | `/expense-reports/<id>` | access | Suppression d'un brouillon (libère ses transactions). 409 `expense_report_not_draft` sinon. Audité `expense_report.delete`. |
| POST | `/expense-reports/<id>/submit` | access | `draft → submitted` : revalide les transactions et recalcule le total au moment de la soumission. 409 `expense_report_invalid_transition` sinon. Audité `expense_report.submit`. |
| POST | `/expense-reports/<id>/approve` | **admin** | `submitted → approved` — jamais par le propriétaire de la note (403 `expense_report_self_decision`, garde atomique avec la transition). Audité `expense_report.approve`. |
| POST | `/expense-reports/<id>/reject` | **admin** | `submitted → rejected` — corps optionnel `{reason?}` (≤ 300) ; libère les transactions claimées. Mêmes gardes qu'approve. Audité `expense_report.reject`. |
| GET | `/expense-reports/<id>/pdf` | access | Note de frais imprimable en français (reportlab). Audité `expense_report.export` (format pdf). |

Intéraction avec les transactions : une transaction référencée par une note non rejetée ne peut être ni supprimée (409 `transaction_in_expense_report`) ni emportée par un rollback d'import — retirez-la de la note (ou supprimez/rouvrez la note) d'abord.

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
| GET | `/accounting/vat/rates` | **Phase 6** — Les taux de TVA de l'utilisateur (défaut 7/13/19). |
| PUT | `/accounting/vat/rates` | **Phase 6** — Remplace les taux (corps `{rates}` : 1 à 8 taux entiers, 1–100, uniques ; 422 `vat_rates_invalid` sinon). Audité `vat_rates.update`. S'applique aux **nouvelles** écritures ; la déclaration continue d'afficher les taux historiques. |
| GET | `/accounting/cash-flow?month=` | **Phase 7 — Trésorerie (F10)** : les 6 mois complets précédant `month` (défaut : mois courant) pour les comptes de caisse et de banque (comptes d'actif de classe 5) — encaissements, décaissements, flux net, solde ; soldes d'ouverture et de clôture ; `forecast` = moyenne arithmétique des 6 flux nets (méthode `mean_net_flow_6m`, sans saisonnalité). |
| GET | `/accounting/cash-flow.xlsx`, `/accounting/cash-flow.pdf` | Exports de la trésorerie (audités `accounting.export`, `statement=cash_flow`). |
| GET | `….xlsx` (`balance-sheet`, `income-statement`, `vat`, `trial-balance`) | Exports Excel (audités `accounting.export`, format xlsx). |
| GET | `….pdf` (`balance-sheet`, `income-statement`, `vat`) | **Phase 6** — Exports PDF imprimables (reportlab, libellés français ; audités `accounting.export`, format pdf). |
| GET/POST/DELETE | `/assets` · `/assets/<id>` | Actifs amortis (linéaire). |

## ML — suggestions & analyse (Sprint 8, Phase 4, Task 9)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/ml/suggest?note=&type=&limit=` | Catégories suggérées (Naive Bayes par utilisateur, confiance softmax). `trained: false` si historique insuffisant (≥ 5 exemples requis). |
| POST | `/ml/auto-label` | **Phase 4** — Étiquetage automatique des transactions sans catégorie (confiance ≥ 0,6 ; compteurs `labeled`/`skipped`). Audité `ml.auto_label`. |
| GET | `/ml/anomalies?days=` | **Phase 4** — Détection d'anomalies (médiane/MAD sur la fenêtre ; `is_anomaly` par transaction). |
| GET | `/ml/recommendations` | **Phase 4** — Recommandations déterministes (risque de dépassement, dépenses récurrentes, suggestions). |
| GET | `/ml/scope/suggest?note=` | **Task 9** — Portée suggérée (`personal`/`professional`) de la note en cours de saisie. Classifieur par utilisateur TF-IDF + LogisticRegression (scikit-learn). Cascade : `user_model` (≥ 10 transactions étiquetées avec note, ≥ 5 par portée — minimum annoncé), `cold_start` en dessous (jeu d'amorçage français embarqué + les étiquettes de l'utilisateur), `rules` si la confiance du modèle < 0,6 (mots-clés français non ambigus), `scope: null` si rien n'est assez confiant. Lecture seule, jamais les données d'un autre utilisateur. |
| POST | `/ml/scope/retrain` | **Task 9** — Retraine le modèle de l'utilisateur et stocke la **version suivante** dans `scope_models` (compteurs, métriques hors-échantillon : précision/rappel/F1 par classe + matrice de confusion sur une validation croisée 80/20 stratifiée et semée, exactitude). Audité `ml.scope_retrain`. Les corrections de portée alimentent le prochain entraînement. |
| GET | `/ml/scope/metrics` | **Task 9** — Version active et ses métriques ; `trained: false` (200 quand même) si jamais entraîné. |

## Notifications (Sprint 8, Phase 8)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/notifications?unread_only=&limit=` | Boîte de réception + compteur non lus. |
| POST | `/notifications/<id>/read` | Marquer lu (idempotent). |
| POST | `/notifications/read-all` | Tout marquer lu. |
| GET/PUT | `/notifications/settings` | Préférences (`budget_alerts`, `weekly_report`, `anomaly_alerts` — **Phase 8**). |

Alertes produites par le serveur : franchissement du seuil (warning) puis de la limite (exceeded) d'un budget du mois courant — un seul envoi par budget/mois/niveau. **Phase 8** : type `anomaly_alert` — une dépense fraîchement créée (POST `/transactions`) signalée par le détecteur médiane/MAD (même fenêtre et constantes que `/ml/anomalies`) produit une notification au plus une fois par transaction (clé de déduplication `anomaly:<id>`), désactivable via `anomaly_alerts`. Les notifications d'anomalie transitent par la collection `notifications` existante : incluses dans l'export (`GET /users/me/export`) et dans la cascade de suppression de compte.

## Assistant financier (Phase 8)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/assistant/ask` | Répond à une question structurée : `type` ∈ `total_by_category`, `biggest_expense`, `budget_status`, `month_over_month`, `top_merchants` ; `period` (`YYYY-MM`, défaut : mois courant) uniquement pour les trois premières — 422 sinon. Réponse : phrase française + `figures` (tous les chiffres utilisés). Sans LLM externe ; `top_merchants` regroupe les notes normalisées des dépenses (pas de champ commerçant). |

Codes d'erreur existants : `bad_json` (400, corps absent/non JSON), `validation_error` (422, type inconnu, période mal formée ou période refusée), `unauthorized` (401).

## Agences & distributeurs (Sprint 8)

| Méthode | Route | Description |
| --- | --- | --- |
| GET | `/branches?lat=&lng=&radius_km=&type=&provider=` | Points du catalogue **démo** (banque sandbox), distance haversine, tri par proximité (rayon ≤ 100 km). |
| GET | `/branches/providers` | Fournisseurs distincts + villes couvertes. |

## Synchronisation hors ligne (Sprint 8)

| Méthode | Route | Description |
| --- | --- | --- |
| POST | `/sync/push` | Lot ≤ 100 mutations `{op: create|update|delete, client_id, transaction_id?, data?}`. Résultats par item : `applied` / `duplicate` (rejeu idempotent) / `noop` (suppression déjà effective) / `error` (enveloppe d'erreur de l'item). **Tâche 10** : `data` accepte la paire `latitude`/`longitude` (création et mise à jour, mêmes règles que l'API) ; des coordonnées invalides = `error` par item sans bloquer le lot. |
| GET | `/sync/pull?since=&page=&page_size=` | Page incrémentale ordonnée par `updated_at` croissant ; `server_time` = curseur suivant (ISO 8601, milliseconde). Les coordonnées éventuelles font partie de la sérialisation. |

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

## Codes d'erreur Sprint 8 + Phase 6 + Phase 7

| Code | HTTP | Contexte |
| --- | --- | --- |
| `self_modification_forbidden` | 409 | Un admin modifie son propre rôle/état. |
| `validation_error` | 422 | Charge invalide (lot sync vide/trop grand, note < 3 caractères, rayon > 100 km…). |
| `document_tag_limit` | 422 | **Tâche 11** — Le document porte déjà 20 étiquettes. |
| `document_tag_not_found` | 404 | **Tâche 11** — Étiquette absente du document lors du retrait. |
| `journal_already_reversed` | 409 | **Phase 6** — L'écriture est déjà extournée (revendication atomique perdue). |
| `journal_is_reversal` | 409 | **Phase 6** — Une extourne ne peut pas être extournée. |
| `vat_rates_invalid` | 422 | **Phase 6** — Taux invalides (1 à 8 taux entiers, 1–100, uniques). |
| `expense_report_not_draft` | 409 | **Phase 7** — Édition/suppression réservées aux brouillons (une note rejetée doit être rouverte par modification). |
| `expense_report_invalid_transition` | 409 | **Phase 7** — Transition de statut interdite (machine à états). |
| `expense_report_transaction_invalid` | 422 | **Phase 7** — Transaction inconnue, étrangère ou de type revenu (aucune fuite d'existence). |
| `expense_report_transaction_in_use` | 409 | **Phase 7** — La transaction appartient déjà à une autre note non rejetée (détails : transaction + note en conflit). |
| `expense_report_self_decision` | 403 | **Phase 7** — Un admin ne peut pas approuver/rejeter sa propre note. |
| `transaction_in_expense_report` | 409 | **Phase 7** — Suppression de transaction (ou rollback d'import) bloquée par une note non rejetée. |

# Changelog

All notable changes to FinSight. The project is versioned by sprint/phase (no
semver releases): each entry maps to a pull request on `main`.

## [Phase 7] — 2026-12-22 — Expense reports (notes de frais)

### Added
- **Expense reports / notes de frais** — new `expense_reports` collection
  (JSON-schema validator + indexes) and nine endpoints under
  `/api/v1/expense-reports`: paginated list with a `status` filter, create,
  get (transactions embedded), update, delete, submit, approve, reject and a
  French PDF export (reportlab). A report is a titled selection of the
  user's EXPENSE transactions with an optional "YYYY-MM" period label.
- **Status machine** — `draft → submitted` (owner submits),
  `submitted → approved | rejected` (an admin decides), `rejected → draft`
  (the owner's edit reopens the report). Every transition is guarded
  atomically inside the repository update (`find_one_and_update` on the
  expected status), so a double submit or a late decision is a 409
  `expense_report_invalid_transition`, never a corrupted report. Edit and
  delete are draft-only (409 `expense_report_not_draft`); a rejected report
  must be reopened by editing it first.
- **One transaction, one non-rejected report** — guaranteed by the
  DATABASE, not just the service: `claimed_transaction_ids` mirrors
  `transaction_ids` while the report is not rejected and backs the unique
  partial index `ux_expense_reports_claims` (a `$ne` filter is not
  expressible in a `partialFilterExpression`; the mirror field is the honest
  way to an atomic guarantee). Rejecting a report `$unset`s the field, which
  releases its transactions for another note. A pre-check produces the
  precise 409 `expense_report_transaction_in_use` (naming the conflicting
  transaction AND report); the index catches the race window.
- **Server-side totals** — the total is computed from the referenced
  transactions at create, update AND submit time (Decimal128, exactly 3 TND
  decimals), never trusted from the wire; a transaction whose amount changed
  between drafting and submission is re-summed at submission.
- **Ownership everywhere** — every owner query is `user_id`-scoped (IDOR →
  404, tested); every referenced transaction must exist, belong to the user
  and be an expense (a foreign or income id → 422
  `expense_report_transaction_invalid`, the same error as an unknown id — no
  existence leak). Approve/reject require the DB-verified admin role and can
  never target the admin's own report (403 `expense_report_self_decision`,
  the `$ne` owner guard is part of the same atomic update as the
  transition).
- **Transaction deletion guard** — a transaction referenced by a
  non-rejected report cannot be deleted (409
  `transaction_in_expense_report`), and an import rollback containing such a
  transaction is refused with the same error. Rejected reports may keep
  dangling references (their claims were released); reopening revalidates
  the whole list and a deleted transaction surfaces as an explicit
  `missing` line instead of disappearing.
- **Account export & deletion cascade** — `expense_reports` joins
  `GET /users/me/export` (15th section, totals serialized with 3 decimals)
  and the Phase 2 deletion cascade, with tests.
- **Audit trail** — `expense_report.create / update / delete / submit /
  approve / reject / export`, recording ids, counts and amounts only (no
  sensitive data; the sanitizer still filters defensively).
- **Mobile (French UI)** — three new screens: the notes de frais list
  (status filter chips, badges, totals, « Charger plus » pagination), the
  create/edit form with a transaction picker over the user's expenses
  (paginated, live total preview, period stepper with a « Aucune période »
  toggle, reopen hint on rejected reports, two-press delete on drafts) and
  the detail screen (status card, decision info incl. the rejection reason,
  embedded lines with a « Transaction supprimée » tombstone, owner actions
  Soumettre / Modifier / Supprimer and « Télécharger le PDF » saved to the
  app cache). Reachable from Réglages → « Notes de frais ».

### Tests
- Backend: 656 passed (+59) — creation/validation (blank title, income,
  foreign/unknown ids, duplicates, period), the claim rule (precise 409,
  claim release on reject, the unique index itself refusing a second claim
  at the database level), list pagination + status filter + IDOR isolation,
  edit rules (draft-only, rejected-reopen, re-claim on reopen, conflicts),
  delete rules, submit (total recomputation, missing-transaction
  revalidation, illegal transitions), approve/reject (role guard, self
  decision guard incl. an admin-owning-the-report case, decision fields,
  claims released), the transaction-deletion and import-rollback guards, the
  French PDF (magic bytes, headers, Content-Disposition, French content
  decoded from the ASCII85+zlib streams, rejection decision shown, audit),
  and the export/cascade wiring.
- Mobile: 188 passed (+19) across 27 suites — list screen (cards, badges,
  filters, pagination, navigation), form screen (picker, live total,
  validation, create, pre-selected edit, reopen hint, two-press delete),
  detail screen (lines, tombstones, submit, delete, rejected reason, PDF
  download).
- Gates re-run on the final tree: pytest --cov 96 %, tsc, eslint (0
  errors / 1 pre-existing warning), prettier, ruff, black, mypy, bandit,
  pip-audit clean (2026-12-22).

### Docs
- `docs/API.md`: new « Notes de frais (Phase 7) » section; error-code table
  extended; export/cascade lines updated (15 sections); routes re-verified
  against the Flask `url_map`.
- `docs/STATUS.md`: the F1–F21 table is gone (the report is not in the
  repo); one honest line per delivered feature instead. Gates and honest
  limitations updated.
- `docs/USER_MANUAL_FR.md`: new « Notes de frais » section.

### Not done (honest list)
- Approve/reject are API-level admin actions (curl/HTTP); the mobile admin
  console does not list other users' submitted notes — no admin listing
  endpoint exists in this phase's scope.
- The reportlab default fonts are not embedded (same as the Phase 6 PDFs);
  accented French renders fine.
- The period label is informational — it does not filter which transactions
  can be included.

## [Phase 8] — 2026-12-22 — Anomaly notifications + financial assistant

### Added
- **Anomaly notifications** — when a newly created expense is flagged by the
  existing median/MAD detector (the exact same detector, window and constants
  as `GET /ml/anomalies`), the server creates a deduplicated in-app
  notification: type `anomaly_alert`, French title/body (« Dépense atypique —
  <catégorie> », amount vs the user's median), and `data` carrying the
  transaction id, median, sample size, z-score and severity. The dedupe key
  `anomaly:<transaction_id>` plus the unique `(user_id, dedupe_key)` index
  guarantee at most one notification per transaction, even under concurrent
  re-evaluations. A new `anomaly_alerts` preference (default on, its own
  toggle next to `budget_alerts` and `weekly_report`) silences them without
  touching budget alerts. Wired on the `POST /transactions` creation path
  only (expenses; incomes are never scored); like budget alerts, an
  evaluation hiccup never fails the request. Anomaly notifications ride the
  existing `notifications` collection, so they are already part of
  `GET /users/me/export` and the account deletion cascade (tested).
- **Financial assistant** — `POST /api/v1/assistant/ask` answers five
  structured question types about the user's own money: `total_by_category`
  (period), `biggest_expense` (period), `budget_status`,
  `month_over_month`, `top_merchants` (period). `period` is a `YYYY-MM`
  month, optional for the three period questions (defaults to the current
  month) and rejected with 422 for the two current-month questions.
  Answers are French sentences built from templates over computed analytics
  — no external LLM, no free text — and every response carries the exact
  figures used (`figures`: totals, per-category buckets, the located
  transaction, budget states with the budgets-service state machine, or the
  month-over-month delta and percentage). Amounts are Decimal128 in storage
  and serialized with 3 decimals; percentages use the French comma.
  `top_merchants` approximates merchants by normalized transaction notes
  (strip + lower + collapse whitespace, the Phase 4 recurring-rule
  normalization) because transactions carry no merchant field.
- **Mobile — assistant chat screen**: suggested question chips (the five
  types), a month stepper driving the period questions, chat-style bubbles
  with the French answer and a « Chiffres utilisés » block rendering the
  returned figures, error and empty states. Reached from the home screen
  (« Assistant »).
- **Mobile — notification preferences**: a third toggle « Alertes de
  dépense atypique » in the notification center, independent of the two
  existing ones.

### Tests
- Backend: `tests/test_anomaly_notifications.py` (flagged expense creates
  the notification with matching figures, consistency with
  `/ml/anomalies`, baseline/normal/income never notify, dedupe on
  re-evaluation, settings toggle respected while budget alerts stay on,
  isolation between users, export inclusion, backdated-outside-window
  silence) and `tests/test_assistant.py` (all five questions with exact
  figures, uncategorized/global buckets, empty answers, default and
  rejected periods, percentage edge cases, note-grouping for merchants,
  isolation between users, invalid questions: unknown type, malformed
  period, period on a current-month question, missing body, 401).
  Existing notification-settings tests updated for the third field.
- Mobile: `AssistantScreen.test.tsx` (chips, period vs current-month
  payloads, stepper, answer + figures rendering, error bubble) and
  `NotificationsScreen.test.tsx` (three toggles, inbox with both alert
  types, independent toggling).

## [Task 9] — 2026-12-22 — Transaction scope (personal/professional) + per-user scikit-learn classifier

### Added
- **Optional `scope` field on transactions** (`personal` | `professional`):
  accepted on create, update, CSV/Excel import (column `scope`/`portée`,
  French aliases `personnel`/`perso`/`professionnel`/`pro`), offline sync
  push (create + update) and returned by every serialization including
  `/sync/pull` and the Phase 2 account export. `""` clears the field on
  update (same convention as `category_id`/`account_id`). `GET /transactions`
  gains a `scope` filter (user-scoped like every other query). The duplicate
  key is deliberately unchanged (Phase 1 semantics preserved).
- **Per-user scope classifier (TF-IDF + LogisticRegression)** —
  `app/ml/scope_classifier.py`: the first real scikit-learn consumer of the
  codebase (`scikit-learn==1.9.1` was pinned since Sprint 8 but unused by
  code; it now genuinely is). Word unigrams + bigrams, accents stripped
  (« Réunion » = « reunion »), `class_weight="balanced"`, fixed seeds — same
  data always trains the same model. Evaluation on a seeded **80/20
  stratified split**: accuracy, precision/recall/F1 **per class** and the raw
  confusion matrix; the serving pipeline is refit on 100 % of the samples.
- **Suggestion cascade** (`GET /ml/scope/suggest?note=`):
  `user_model` when the user owns ≥ **10 scope-labelled transactions with a
  note** (≥ **5 per scope** — the stated minimum), `cold_start` below it
  (shipped 44-note French seed dataset, `app/ml/scope_seed.py`, plus the
  user's own labels), `rules` when the model's winning probability stays
  below 0.6 (unambiguous French keyword rules), `scope: null` when nothing
  was confident enough. Read-only; never another user's data.
- **Retrain & metrics** — `POST /ml/scope/retrain` (audited
  `ml.scope_retrain`) trains the same cascade and stores **versioned model
  metadata** in the new `scope_models` collection (version, source, labelled
  counts, class counts, held-out metrics, estimator, timestamp — no pickle,
  no binary artifact: the model is deterministically rebuilt from the user's
  transactions). `GET /ml/scope/metrics` returns the active version
  (`trained: false`, still 200, when the user never retrained). Corrections
  — a user fixing a transaction's scope — are ordinary updates: the next
  suggest/retrain reads the newest labels, so every correction feeds the
  next model (covered by a test).
- **Training script** — `backend/scripts/train_scope_model.py`: prints a
  REAL metrics report (precision/recall/F1 per class, confusion matrix,
  accuracy) on a seeded synthetic dataset (deterministic, reproducible — no
  database needed); `--user EMAIL` retrains one live user's model from
  MongoDB and stores the next version.
- **Test-infra reliability fix** — `backend/scripts/start_test_mongo.mjs`
  now starts mongod with `--wiredTigerCacheSizeGB 0.25`: the default cache
  (50 % of RAM − 1 GB) let a full local suite balloon mongod past small
  containers' memory limit, where the OOM killer reaped it mid-run (every
  later test failed with pymongo `AutoReconnect`). The test data is tiny;
  CI is unaffected (GitHub Actions uses a MongoDB service container).
- **Account lifecycle**: `scope_models` joined the Phase 2 data export
  (`GET /users/me/export`, `counts.scope_models`) and the account deletion
  cascade (self-service and admin routes share the same implementation).
- **Mobile**: the transaction form gains a « Portée » selector (Non définie /
  Personnel / Professionnel) with the ML suggestion chip (« Portée suggérée :
  Professionnel · 64 % ») — tap to apply, pick another chip to correct; the
  suggestion hides once a scope is chosen. The transactions list shows
  « Pro » / « Perso » badges on scoped rows. Edit mode prefills and can
  clear the scope. `TransactionInput`/`TransactionFilters` carry `scope`.

### Tests
- Backend: 644 passed (+47) — scope field validation (422 envelope, round
  trips, update + clear, list filter, user-scoped filters), CSV import
  (aliases, missing column, all-or-nothing invalid scope), sync push/pull,
  suggest (cold start, user model at the minimum, swapped-labels learning,
  no-confident-answer null, IDOR: another user's labels never train my
  model, unlabelled notes don't train), retrain (cold start vs user source,
  metrics shape, versions increment, corrections feed retraining, audit
  entry without sensitive data, per-user isolation), metrics (untrained 200,
  latest version, user scoping), export/cascade inclusion of `scope_models`,
  and the classifier unit contract (rules, determinism, seed balance).
- Mobile: 175 passed (+6) across 24 suites — scope selector submit, ML
  suggestion display + apply, manual correction hides the suggestion,
  no-confidence case, edit-mode prefill/clear, « Pro »/« Perso » badges.
- The full doc-vs-code verification of `docs/API.md` against the Flask
  `url_map` was redone on 2026-12-22 (task 9 routes included).

## [Task 10] — 2026-12-22 — Geolocated transactions: optional coordinates + Leaflet/OpenStreetMap expense map

### Added
- **Optional `latitude`/`longitude` on transactions** (WGS84 decimal degrees):
  accepted on create and update with full validation — both-or-neither pair
  rule (`latitude` alone is a 422), geographic ranges enforced
  (`-90 ≤ latitude ≤ 90`, `-180 ≤ longitude ≤ 180`; boundaries accepted,
  `NaN`/`Infinity` rejected by the same constraints), and `null` + `null`
  clears the stored location. An identical pair on update is not written
  (no version bump on a no-op edit, same rule as `note`). Coordinates are
  serialized by every path: `GET /transactions`, `GET /transactions/<id>`,
  `/sync/pull`, batch results, and the Phase 2 account export. The audit
  log records the field *names* on update (`fields: ["latitude",
  "longitude"]`) but never the coordinate values — a position is a
  quasi-identifier, and ids/values only is the existing audit contract.
- **`has_location` list filter** — `GET /transactions?has_location=true|false`
  returns only geolocated (or only unlocated) transactions, composable with
  the existing `type`/`category_id`/date filters; the map screen uses it so
  unlocated rows never waste a page slot.
- **CSV/Excel import of coordinates** — optional columns
  `latitude`/`lat` and `longitude`/`lng`/`long` (English + common aliases,
  case-insensitive, French decimal comma accepted like amounts). A file
  mapping only one of the two columns is rejected up front (415
  `import_invalid_file`, "coordinates come in pairs"); row-level problems
  (out of range, non-numeric, half-filled pair) fail the whole file with a
  field-level error (`latitude`/`longitude`/`coordinates`), all-or-nothing
  rule unchanged. The dry-run `/imports/analyze` reports the same row
  errors. Bank sandbox rows carry no coordinates (provider data).
- **Offline sync carries coordinates** — `/sync/push` create items accept
  the pair; update items set it, clear it (both `null`) or fail per item
  (out-of-range coordinates become a `status: "error"` result with the
  validation envelope, never blocking the rest of the queue).
- **Mobile: location capture in the transaction form** — a
  « Localisation (optionnelle) » section with « Utiliser ma position »
  (expo-location, foreground permission asked on tap, never on mount),
  the captured pair shown as `36.8065, 10.1815` with a « Retirer » action,
  French error banners on permission denial / unavailable position, and
  edit-mode prefill of an existing location. The permission request,
  capture, removal, prefill and both submit payloads are unit-tested with a
  mocked expo-location.
- **Mobile: expenses map (« Carte des dépenses »)** — a new stack screen
  (button on the transactions screen) drawing the user's geolocated
  expenses as colored circle markers on **Leaflet 1.9.4 + OpenStreetMap
  raster tiles inside react-native-webview**. Leaflet and the tiles load
  from their public, key-free CDNs at runtime — **no API key, secret or
  paid tile provider is embedded in the bundle** (asserted by a test
  scanning the generated HTML for `key`/`token` parameters). Period filter
  (Ce mois-ci / 3 mois / 12 mois / Tout) and category chips feed the
  `has_location=true` query; every page is walked automatically
  (100/page) so the canvas shows the full filtered set; page 1 is served
  from the Phase 5 offline read cache (tiles still need network — same
  honest limitation as the branch map). Tapping a marker shows a Leaflet
  popup and a detail card (note/category, TND amount, date, coordinates)
  via the webview postMessage bridge.

### Tests
- Backend: 629 passed (+32) — `tests/test_transaction_location.py`: create
  roundtrip + boundaries, out-of-range/NaN/Infinity/half-pair/non-numeric
  rejections, update set/move/clear/no-op/422s, foreign-transaction IDOR on
  the new fields, `has_location` filter (true/false/composed/invalid),
  CSV import (aliases, French comma, missing pair column, row errors,
  analyze dry-run, Excel), offline sync (create, clear, per-item error,
  pull serialization) and the account export carrying the coordinates.
- Mobile: 179 passed (+10) across 25 suites, three consecutive green runs
  — form: capture + submit payload, remove, permission denied, edit
  prefill/clear (existing assertions extended with the new payload fields);
  map screen: geolocated-only query, Leaflet/OSM HTML with no API-key
  parameter, automatic pagination, period filter, category filter, pin
  selection detail card, empty state.

## [Tâche 11] — 2026-12-22 — Recherche de transactions, étiquettes et rétention des documents

### Added
- **Recherche de transactions (`q`)** — `GET /transactions?q=` : recherche de
  sous-chaîne dans la note, insensible à la casse **et aux accents**
  (`q=CAFE` trouve « Café », `q=impots` trouve « Impôts »), combinable aux
  filtres existants (`type`, `catégorie`, `compte`, dates) et à la pagination
  (`total`/`total_pages` reflètent le résultat filtré). Implémentation : une
  copie normalisée `note_norm` (casefold + NFKD sans diacritiques, espaces
  collés) est maintenue par le dépôt sur **tous** les chemins d'écriture
  (création, modification, import CSV/Excel, sync bancaire, push hors ligne,
  brouillons de reçus) ; la requête échappe la recherche normalisée (`re.escape`)
  — `q=.*` ne matche pas tout. Les MongoDB collations étant ignorées par
  `$regex`, la copie normalisée est l'approche portable. Une transaction sans
  note n'est jamais renvoyée. Barre « Rechercher dans les notes… » dans
  l'app mobile (appliquée au bouton, combinée aux pastilles Dépenses/Revenus).
- **Script de rattrapage** — `backend/scripts/backfill_search_fields.py` :
  répare idempotentement les lignes écrites avant la Tâche 11 (`note_norm`
  absent sur les transactions, métadonnées de recherche absentes sur les
  fichiers GridFS). Refuse de tourner hors d'une base `finsight*`.
- **Étiquettes de documents** — `POST /documents/<id>/tags` (ajout,
  idempotent sur les variantes casse/accents : « FACTURÉ » après « Facture »
  est un no-op) et `DELETE /documents/<id>/tags/<tag>` (retrait, 404
  `document_tag_not_found` si absente). Limites : 1–40 caractères, 20
  étiquettes par document (422 `document_tag_limit`). Les tableaux
  `metadata.tags` (orthographe d'origine) et `metadata.tags_norm` (copie
  normalisée) sont maintenus en phase par `$addToSet`/`$pull` appariés.
  Chaque opération est scopée par propriétaire (IDOR → 404) et auditée
  (`document.tag_add` / `document.tag_remove`, compteur seulement — le texte
  de l'étiquette n'est jamais écrit dans le journal d'audit).
- **Drapeau de rétention** — `PATCH /documents/<id>` `{retention: bool}` :
  marque un justificatif à conserver (obligation comptable). Poser la valeur
  courante est un no-op 200 ; `{retention: null}` est refusé (422). Audité
  `document.retention_update`. Commutateur « Rétention » par reçu dans l'app.
- **Liste de documents filtrable et paginée** — `GET /documents` gagne `q`
  (recherche sur le **nom de fichier ET les étiquettes**, insensible
  casse/accents), `tags=a,b` (le document doit porter TOUTES les étiquettes,
  `$all` sur les copies normalisées), `retention=true|false` et la pagination
  `page`/`page_size` (enveloppe `{items, page, page_size, total, total_pages}`,
  comme les transactions ; l'ancien plafond implicite de 200 disparaît).
  `transaction_id` continue de fonctionner. Dans l'app : barre de recherche,
  pastilles d'étiquettes (issues des reçus chargés), filtre « Rétention » et
  « Charger plus ».
- **Export & suppression de compte** : les étiquettes, la rétention et les
  copies normalisées vivent dans les métadonnées GridFS existantes — aucune
  nouvelle collection : l'export `GET /users/me/export` et la cascade de
  suppression couvrent les nouveaux champs sans changement (testé).

### Tests
- Backend : +34 tests, 631 au total (597 avant) — `TestNoteSearch` × 9
  (casse/accents, échappement regex, IDOR, import, mise à jour, pagination
  combinée) et +25 sur les documents : `TestTags` × 9, `TestDocumentSearch`
  × 4, `TestDocumentFilters` × 6, `TestRetention` × 4, `TestExportAndBackfill`
  × 2 (dont un test de bout en bout du script de rattrapage en
  sous-processus). Couverture 96 %.
- Mobile : +9 tests jest, 178 au total (169 avant) — recherche de notes avec
  effacement, filtre rétention, pastilles d'étiquettes, ajout/retrait
  d'étiquette, commutateur rétention, erreur 422 en français, Charger plus.

## [Phase 7 — cash-flow] — 2026-12-15 — F10: cash-flow report and forecast

### Added
- `GET /accounting/cash-flow?month=` (+ `.xlsx`, `.pdf`): monthly inflow
  (debits), outflow (credits), net flow and closing balance of the cash and
  bank accounts (class-5 asset accounts, codes 531/532) over the **6 complete
  months before the reference month**, with the opening and closing balances.
  The balance opening the window is every cash/bank movement before it.
- **Forecast** for the reference month = **arithmetic mean of the six net
  flows** (`method: mean_net_flow_6m`, rounded half-up to 3 decimals; no
  seasonality or trend). Stated in the API, the Excel/PDF notes and the app.
- New repository aggregation `JournalEntriesRepository.monthly_flows`
  (one `$group` by `YYYY-MM`, restricted to the user and to the cash accounts).
- Mobile: « Trésorerie (caisse et banques) » section on the Accounting screen
  (6 monthly net flows, opening/closing balances, forecast + method) and
  Excel/PDF export buttons.

### Tests
- Backend 597 -> **607 passed**, coverage 96 % (10 tests in `test_cash_flow.py`:
  window, opening/closing, non-cash entries ignored, reference month excluded,
  forecast value 166.667 on a known book, year boundary, negative balance, empty
  book, other user sees nothing, auth, bad month, xlsx/pdf, audit without amounts).
- Mobile 169 -> **171 passed** × 3 consecutive runs (2 tests: section +
  forecast method, Excel/PDF export).

### Limits
- Cash/bank accounts are identified by code class 5 and type asset (the default
  chart). The forecast is a plain mean: it ignores seasonality and known future flows.

## [Phase 6] — 2026-12-12 — Accounting completion: extournes, signed VAT, balance, configurable rates, PDF

### Added
- **Journal-entry reversal (« extourne »)** — `POST /journal-entries/<id>/reverse`:
  appends the mirror entry (debit ↔ credit swapped, every amount stays
  positive, VAT lines kept) and links the pair both ways (`reversal_of` on
  the mirror, `reversed_by` on the original). The claim on the original is
  atomic (`find_one_and_update` on a `reversed_by`-absent filter), so two
  concurrent reversals can never both win; the loser's mirror is deleted as
  compensation and 409 `journal_already_reversed` is raised. Reversing a
  reversal is refused with 409 `journal_is_reversal`. Optional body
  `{date?, reference?, note?}` — defaults: today, `EXT-<id>`, « Extourne de
  l'écriture … ». Audited `journal.reverse` (ids and total, no line detail).
  Original entries are never rewritten — only the link and `version` change.
- **Signed VAT aggregation**: `vat_by_account_month` now sums signed bases
  and amounts (side sign), so a reversal nets its VAT in the quarter of
  **its own date** instead of adding it back — an extourne behaves like a
  real « avoir » and a quarter can legitimately go negative. The
  declaration lists the union of configured rates and rates actually found
  in the year's entries (history never disappears).
- **Trial balance (« balance générale »)** — `GET /accounting/trial-balance`
  and `trial-balance.xlsx`: every chart account in code order (zero rows
  included), cumulative debit/credit sums as of a month end, and the
  `balanced` check (total débits = total crédits).
- **Configurable VAT rates** — `GET`/`PUT /accounting/vat/rates`: 1 to 8
  whole-number rates per user (1–100, unique, stored sorted), default
  7/13/19. New journal entries are validated against the user's rates
  (`vat_rate_invalid` otherwise); the mobile journal form builds its chips
  from them and the accounting screen gains a « Taux de TVA » editor
  (remove/add/save). Audited `vat_rates.update`. The `vat_settings`
  collection is user-scoped, joined the Phase 2 data export and the account
  deletion cascade.
- **PDF exports (reportlab)** — `GET /accounting/{balance-sheet,income-statement,vat}.pdf`:
  printable French statements (A4, styled tables, French-formatted amounts
  « 1 119,000 »), audited `accounting.export` with `format: "pdf"`. The
  accounting screen gains « Exporter … (PDF) » buttons next to the Excel
  ones. `reportlab` was already a pinned dependency (Sprint 6 reports) —
  zero new packages.
- **Journal screen (mobile)**: the entry list is now an infinite query —
  « Charger plus » loads the next page (20/page); page 1 goes through the
  Phase 5 offline read cache (« données locales » banner); every reversible
  entry gets an « Extourner » action and linked entries show « Extournée » /
  « Extourne » badges instead. Statements, trial balance, chart and VAT
  rates all run through the cached-query wrapper for offline reads.

### Tests
- Backend: 597 passed (+25) — reversal mirror/links/audit, both 409 rules,
  reversal IDOR (foreign/unknown/malformed ids), balance-sheet and VAT
  netting through the signed aggregation, trial balance (13 accounts, month
  window, xlsx, user scoping), VAT rates (defaults, update+audit, entry
  validation, historical rates after reconfiguration, bounds, per-user
  isolation), PDF exports (magic bytes, French content decoded from the
  ASCII85+zlib streams, audit trail, 401/422), and `vat_settings` added to
  the Phase 2 deletion-cascade check.
- Mobile: 169 passed (+7) across 24 suites, three consecutive green runs —
  JournalScreen (Extourner action, badges, Charger plus, configured-rate
  chips), AccountingScreen (trial-balance section, PDF export, rates
  editor).
- Gates re-run on the final tree: pytest --cov 96 %, tsc, eslint (0
  errors / 1 pre-existing warning), prettier, ruff, black, mypy (110
  files), bandit (unchanged 10-Low baseline, none in Phase 6 code),
  pip-audit clean (2026-12-12).

### Docs
- `docs/API.md` fully re-verified against the Flask `url_map`: corrected
  stale routes (`/stats/dashboard`, `/imports/upload`, `/documents/base64`,
  `/reports/monthly`, `/accounting/ledger-accounts`, `/journal`,
  `/accounting/vat-summary`) and added the missing Phase 3/4/6 endpoints.
- `docs/STATUS.md`: F9/F11/F12/F14 filled with evidence; gates and honest
  limitations updated. `docs/USER_MANUAL_FR.md`: new « Comptabilité :
  extournes, balance, TVA » section.

### Not done (honest list)
- The CI workflow is still not on GitHub (Workflows permission missing).
- npm audit and the final review snapshot zip remain for the final
  hardening phase.

## [Phase 5] — 2026-12-07 — Offline read cache + branch map

### Added
- Offline SQLite **read cache** (`mobile/src/offline/readCache.ts`): the
  Sprint 8 outbox already queues writes offline; reads now follow. A new
  `readThrough(key, fetcher)` helper is network-first — a successful fetch
  writes the payload to a dedicated `finsight-cache.db` (best-effort: a
  broken database degrades to network-only), and only when the request
  never reaches the server (`ApiRequestError` status 0) does it serve the
  last cached payload. Server errors (4xx/5xx) are rethrown as-is — an
  online error is never masked by stale data. Bounds: entries older than
  30 days are purged on write and at most 200 keys are kept (ties broken
  by rowid so the oldest inserted is evicted first).
- `useCachedQuery` — a `useQuery` wrapper exposing `cachedAt`/`isStale`;
  wired into `useStatsSummary`, `useAccounts`, `useBudgets`, `useBranches`
  and the transactions infinite list (page 1 only — deeper pages need
  network). Screens show a French amber banner (« Hors ligne — données
  locales du … ») via the new `StaleDataBanner` on the dashboard, the
  transactions list and the map screen.
- **Privacy boundary**: `clearSession` in the auth store now wipes the
  read cache, covering logout, logout-all-devices and session expiry —
  a shared device never serves one user's numbers to the next.
- **Branch map** (`mobile/src/screens/branches/BranchMapScreen.tsx`, French
  UI): the locator's results drawn on a map. The map is an inline-HTML
  slippy map inside `react-native-webview` (already a dependency, until
  now unused — zero new packages): OpenStreetMap raster tiles in Web
  Mercator projection, drag-to-pan, +/- zoom (levels 6-16), colour-coded
  pins (agences vs distributeurs) that post their id back via
  `postMessage` to show the familiar detail card with distance and
  open-in-maps. Reachable from the locator's new « Vue carte » button.
  Branch results come from the cached `useBranches` query, so pins still
  render offline (tiles need network — an honest limitation, stated in
  the UI).
- Global jest mock for `expo-sqlite` (in-memory, statement-matched) so the
  real hooks run under test; unknown statements throw loudly.

### Tests
- `readCache.test.ts` — write-through, offline fallback, offline-no-cache
  rethrow, server-error rethrow, session-end clearing, 200-key bound with
  oldest-first eviction.
- `BranchMapScreen.test.tsx` — locate gate, WebView html (OSM tiles + both
  pins + coordinates), type filter, pin-selection detail card, offline
  stale-cache path (pins from cache + banner).
- `authStore.test.ts` — logout wipes the read cache (shared-device
  privacy).

### Known limitations (honest list)
- Only page 1 of the transactions list is cached offline; deeper pages
  and every mutation still require network (mutations via the outbox).
- Cached payloads are served regardless of age (the banner shows the
  fetch date); 30-day-old entries are merely purged from storage.
- Map tiles require network; offline the canvas stays blank while pins
  keep their positions. The branch catalog remains the sandbox demo data
  (approximate city-centre coordinates), and the map has no
  rotate/satellite modes (zoom limited to levels 6-16).
- `react-native-webview` renders the map; on platforms without a WebView
  engine the screen degrades to the placeholder/error states.

## [Phase 4] — 2026-12-06 — ML insights: auto-labeling, anomaly detection, recommendations

### Added
- `POST /ml/auto-label` — categorize the user's unlabeled transactions with
  their own per-user Naive Bayes model. One model per transaction type
  (an expense note can never land in an income category); an assignment
  happens only when the top softmax prediction reaches 0.6 and the category
  is still owned and alive. `dry_run: true` previews without writing (and
  without auditing). Response: `trained`, `candidates`, `labeled`,
  `skipped`, `average_confidence` and the applied `items`. Bounded at 100
  candidates per call; audited as `ml.auto_label` with the counts.
- `GET /ml/anomalies?days=180` — robust anomaly detection over the user's
  own expenses: each expense is scored with the modified z-score
  (0.6745 · (x − median) / MAD) against the same category's prior expenses
  strictly before it, inside the scan window (7-365 days). A category needs
  8+ priors before its later expenses are scored; a zero MAD is floored at
  5 % of the median (constant baselines stay scoreable without "infinite"
  scores after one outlier contaminates the deviations). Severity `high`
  from 2× the threshold. Newest-first, capped at 50 items.
- `GET /ml/recommendations` — four deterministic rules over the last 6
  months of the user's expenses, ordered risk-first, capped at 5 items:
  `budget_overrun_risk` (linear month-end projection vs this month's
  budget), `recurring_expense` (same note at a ~monthly cadence — gaps
  25-35 days, amounts within ±20 % of the median, 3+ occurrences),
  `budget_suggestion` (median monthly spend for unbudgeted categories
  active 2+ of the last 3 months), `savings_hint` (20 % of the top expense
  category's mean monthly total).
- Mobile (French UI): a new **Insights** screen (reachable from a third
  quick link on the home dashboard) with three sections — detected
  anomalies (amount, category median, z-score, severity), the
  recommendations with per-kind detail lines, and the auto-label card
  (dry-run preview count, run button, result summary with skipped count
  and average confidence). New hooks `useAnomalies`, `useRecommendations`,
  `useAutoLabelPreview`, `useAutoLabel` (invalidates transactions, stats
  and ML queries after an apply).
- Backend constants: `ML_AUTO_LABEL_THRESHOLD` (0.6), `ML_AUTO_LABEL_MAX`
  (100), `ML_ANOMALY_MAX_RESULTS` (50), `ML_ANOMALY_Z_THRESHOLD` (3.5),
  `ML_ANOMALY_MIN_SAMPLES` (8), `ML_ANOMALY_WINDOW_DAYS` (180),
  `ML_RECOMMENDATION_MONTHS` (6), `ML_MAX_RECOMMENDATIONS` (5),
  `ML_RECURRING_MIN_OCCURRENCES` (3), `ML_RECURRING_GAP_TOLERANCE_DAYS`
  (5), `ML_RECURRING_AMOUNT_TOLERANCE` (0.2); audit action
  `ml.auto_label`.
- Tests: +50 backend (detector math incl. zero-MAD floor and contamination
  case, every recommendation rule, endpoint IDOR isolation, dry-run
  immutability, audit written-on-apply-only, persistence, cross-user
  safety, window validation; dates computed relative to now so the tests
  hold on any run date) and +6 mobile (anomaly/recommendation rendering
  with French labels and 3-decimal TND, empty and not-trained states,
  preview-then-apply flow, home navigation).

### Honest limitations
- Anomaly detection is a robust-statistics heuristic (median/MAD), not a
  trained model; baselines are built inside the scan window only (a
  category's older history does not count), and priors include earlier
  anomalies (contamination — the median/MAD choice limits the damage).
- Recommendations are deterministic rules over the user's own history,
  not learned preferences; the overrun projection is a linear
  extrapolation of month-to-date spending (no seasonality, no per-day
  pattern).
- The Naive Bayes softmax confidence is not a calibrated probability
  (same as Phase 3); the 0.6 auto-label bar is a tuned constant, not a
  statistical guarantee. Low-confidence candidates are skipped, never
  guessed.
- Recurring detection matches literal notes (case/spacing-normalized);
  there is no merchant field, so "Netflix" vs "NETFLIX ABONNEMENT" vs
  "Abonnement streaming" are different series.
- Auto-labeling updates `category_id` only; it never touches amounts,
  dates or notes, and does not emit notifications.

## [Phase 3] — 2026-12-06 — OCR improvements: VAT extraction, confidence scores, pending drafts

### Added
- OCR word confidence: the engine runs a single Tesseract `image_to_data`
  pass and reports the mean per-word confidence (0-100) with the raw text
  (`ocr_confidence` on the scan; `null` when no word was recognized).
- VAT (TVA) extraction from receipt scans, exposed as `vat` (TND string,
  exactly 3 decimals) and `vat_rate` on the scan result. Heuristics: an
  explicit `TOTAL TVA` line wins; otherwise per-rate lines ("TVA 19% 0.640")
  are summed over distinct rates (a single line keeps its rate); zero /
  negative values and anything ≥ the grand total are rejected; "TVA
  incluse" lines are read as the grand total, never the tax; rate markers
  are stripped so a bare "19" is never mistaken for a money token.
- Per-field extraction scores (amount .35 / date .25 / merchant .25 / vat
  .15, scored by extraction method) blended 50/50 with the OCR word
  confidence into one 0-100 `confidence` on every scan; without OCR data it
  degrades to the field score alone.
- Pending receipt drafts — a two-step, reviewable scan-to-transaction flow:
  - `POST /receipts/<id>/draft` freezes the latest scan (amount, date,
    merchant as note) on the document metadata. A draft is **not** a
    transaction: statistics, budgets and ML never see it. 409s:
    `receipt_draft_no_scan`, `receipt_draft_no_amount`,
    `receipt_draft_exists`, `document_already_linked`.
  - `POST /receipts/<id>/draft/confirm` creates the expense transaction
    through the regular transaction creation path (category kind, account
    ownership, TND amount rules) with optional body overrides
    (amount/date/note/category_id/account_id; a date is required — 422 —
    when neither the scan nor the body has one) and links the receipt in
    one repository update guarded on the pending state, so a double
    submission cannot create two transactions.
  - `POST /receipts/<id>/draft/discard` drops the pending draft; the stored
    scan stays.
  - `DocumentPublic` gains a `draft` object (`status`, `amount`, `date`,
    `note`, `created_at`, `transaction_id`/`confirmed_at` once confirmed).
- Audit trail: `receipt.draft.create`, `receipt.draft.confirm`,
  `receipt.draft.discard` actions; confirmation also logs the classic
  `document.attach`.
- Mobile (French UI): scan results show the TVA line (with the printed
  rate when there is one) and a "Confiance : X %" indicator; a pending
  draft renders as a card with Confirmer / Abandonner, an optional date
  input when the scan could not read the receipt date, and French error
  strings for the five draft error codes.
- 34 backend tests (VAT parsing heuristics incl. French thousands
  separators and inclusive-VAT lines, confidence blending, draft lifecycle,
  overrides, double-confirm, IDOR isolation, audit entries, error codes)
  and 6 mobile tests (scan display with TVA/confidence, draft
  create/confirm/discard, date requirement, French error mapping).

### Security
- Every draft endpoint is user-scoped like all document accessors (IDOR →
  404, tested); confirm and discard are guarded atomically on the pending
  state inside the repository, so races cannot double-create or double-link.
- Draft confirmation reuses the regular transaction validation — no
  parallel, weaker path exists.

### Fixed
- Literal `\n` artifact and Prettier drift in
  `mobile/src/__tests__/ReceiptsScreen.test.tsx` introduced while the
  branch was being pushed (rendering/formatting only; the suite passed
  before and after the fix).

### Known limitations (honest)
- The scan `confidence` is a heuristic blend (extraction-method weights ×
  OCR word confidence), not a calibrated probability.
- When a receipt prints several distinct VAT rates, only the summed amount
  is kept — the rate is reported as unknown.
- If a confirm loses the pending-state race after its transaction was
  created, the client gets 409 `receipt_draft_not_found` and that
  transaction stays unlinked (visible in the list; the receipt can be
  re-drafted). The window is one repository round-trip.

## [Phase 2] — 2026-12-06 — Account deletion, data export, admin user deletion

### Added
- `GET /users/me/export`: complete JSON export of the user's data —
  profile plus 13 sections (entities, accounts, categories, transactions,
  budgets, imports, bank_links, journal_entries, ledger_accounts, assets,
  notifications, notification_settings, documents) with a `counts` summary.
  Ids are strings, dates ISO-8601, amounts strings with exactly 3 decimals
  (Decimal128 → millimes). GridFS documents export their metadata only —
  binary contents stay individually downloadable while the account exists.
  Every export is audited as `data.export`.
- `POST /users/me/delete`: permanent self-service account deletion. The
  current password is required (a stolen access token must never be enough);
  wrong password → 403 `current_password_invalid`.
- `DELETE /admin/users/<id>`: admin-side deletion of another user (never
  yourself → 409 `self_modification_forbidden`; unknown → 404). Shares the
  exact same cascade as the self-service route.
- Mobile Settings screen (French UI): "Données & confidentialité" section
  with the export button (per-section counts card + share via the system
  sheet, no new dependency) and a two-step account-deletion flow
  (password → confirmation), clearing the local session on success.
- Mobile Admin console: "Supprimer" action with a confirmation card on
  every non-self user row.

### Security
- The deletion cascade removes everything the user owns across 14
  user-scoped collections plus GridFS files **and** chunks, and physically
  deletes refresh tokens. `audit_logs` are deliberately kept (security
  evidence; entries carry the user id only — the email is not retained).
  `branches` (global demo catalog) is untouched.
- All export/deletion queries are `user_id`-scoped (IDOR: an export never
  contains another user's rows — tested); the admin route requires an
  active admin verified in the database at request time.
- Audit key names avoid the sanitizer's sensitive markers (refresh-token
  removals are logged as `deleted_sessions`).

### Known limitations (honest)
- The cascade is a sequence of single-collection deletions, not one
  multi-document transaction (standalone MongoDB has none); the user
  document is deleted last, and per-collection counts are returned and
  audited so any partial failure is visible.
- The export embeds document metadata, not binary file contents.

## [Phase 1] — 2026-12-06 — Import duplicate detection

### Added
- Duplicate detection for file imports: a row repeating the key
  (account, date, type, exact TND amount, category) of an earlier row of
  the same file or of an existing transaction of the same user is flagged
  as a duplicate (the note is deliberately not part of the key).
- `skip_duplicates` parameter on `POST /imports` (multipart form field and
  JSON body, default **true**): duplicates are skipped and counted in
  `counts.duplicates` (and `counts.skipped`); with `false` everything is
  imported, duplicates included.
- `POST /imports/analyze` dry-run endpoint: validates rows and reports
  duplicates with their reason (`in_file` / `existing`) without importing
  or persisting anything; audited as `import.analyze`.
- Mobile ImportsScreen (French UI): "Ignorer les doublons" switch (default
  on), duplicate counts in the import banner and history cards, and an
  "Analyser" button showing the dry-run report.

### Security
- Duplicate lookups are scoped by `user_id` (IDOR: another user's identical
  transaction is never a duplicate); amounts compared as exact Decimal128
  values (3 decimals); audit log records `skip_duplicates` and the
  duplicate count on every import.

### Tests
- Backend: 16 new tests (in-file vs existing duplicates, key precision,
  IDOR isolation, account scoping, rollback interplay, dry-run analysis,
  audit trail) — 469 passed, 96% coverage.
- Mobile: ImportsScreen tests extended (switch, duplicate banners, dry-run
  analysis) — 128 passed across 19 suites, 3 consecutive green runs.

## [Phase 0] — 2026-12-05 — Housekeeping

### Merged
- Sprint 8 branch `feat/sprint8-ml-sync-notifications` merged into `main`
  (PR #9, squash `4606c60`) — ML categorization, offline sync, notifications,
  branches, admin console, security headers, full `docs/` set.

### Fixed
- Mobile: flaky `BudgetFormScreen` first test under parallel worker load —
  `jest.config.js` now sets `testTimeout: 15000`. Full suite verified green
  **3 consecutive runs** (124/124 each) both before and after the formatting
  pass below.

### Changed
- Mobile: 19 files reformatted with Prettier 3.10.1 (line wrapping only, no
  semantic change) so `npm run format:check` passes. `tsc --noEmit` and the
  full Jest suite re-verified green afterwards.

### Chore
- `.gitignore`: added `coverage.json` and `.mypy_cache/` (`.coverage`,
  `.pytest_cache/`, `.ruff_cache/`, `__pycache__/` were already listed);
  verified no cache artifacts are committed on `main`.
- New `docs/CHANGELOG.md` and `docs/STATUS.md`.

## [Sprint 8] — 2026-12-04 — ML, offline sync, notifications, branches, admin

PR #9. ML transaction categorizer (per-user model, `ml` API), offline sync
(`sync/push`, `sync/pull`), notifications + push tokens, branches CRUD, admin
console (DB-verified role guard), security headers middleware; mobile offline
outbox (SQLite + worker), Admin/Branches/Notifications screens; 7 docs files.

## [Sprint 7] — 2026-12-03 — Accounting

PR #7 (+ mypy sync PR #8). Double-entry journal, chart of accounts, balance
sheet, income statement, VAT, assets with depreciation, Excel exports.

## [Sprint 6] — 2026-12-03 — Receipt OCR & reports

PR #6. Tesseract OCR with OpenCV preprocessing on GridFS receipts, matching,
expense reports (JSON + PDF).

## [Sprint 5] — 2026-12-03 — Imports, bank sandbox, documents

PR #5. CSV/Excel import with all-or-nothing validation + rollback, bank
provider interface + deterministic sandbox, GridFS documents; backfill of
users/entities/accounts.

## [Sprint 4] — 2026-12-02 — Budgets

PR #4. Monthly expense caps with live TND progress, threshold alerts.

## [Sprint 3] — 2026-12-02 — Statistics & dashboard

PR #3. Aggregation endpoint (Decimal128 exact sums) + mobile dashboard with
charts.

## [Sprint 2] — 2026-12-01 — Transactions & categories

PR #2. Money core (TND, 3 decimals, Decimal128), transactions/categories CRUD
with IDOR protection, French mobile UI.

## [Sprint 1] — 2026-12-01 — Foundation

Repo, docker-compose, Flask factory, JWT auth with refresh rotation, audit
log, Expo skeleton. CI workflow file still local-only (GitHub App lacks the
Workflows permission — see STATUS).

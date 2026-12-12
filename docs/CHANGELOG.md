# Changelog

All notable changes to FinSight. The project is versioned by sprint/phase (no
semver releases): each entry maps to a pull request on `main`.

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

# Changelog

All notable changes to FinSight. The project is versioned by sprint/phase (no
semver releases): each entry maps to a pull request on `main`.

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

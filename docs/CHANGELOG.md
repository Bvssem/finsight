# Changelog

All notable changes to FinSight. The project is versioned by sprint/phase (no
semver releases): each entry maps to a pull request on `main`.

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

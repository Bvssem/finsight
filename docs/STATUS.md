# FinSight — Requirements Status

> Last updated: 2026-12-07 (Phase 5 — offline read cache + branch map).
> Status legend: **Done** / **Partial** / **Not done**. "Evidence" names a file
> or test in this repository that substantiates the status. Only statuses that
> can be backed by the repo are claimed.

## Internship-report requirements (F1–F21)

The F1–F21 identifiers are defined in the written internship report, which is
**not part of this repository**. The requirement wording is needed to fill this
table; no statuses are invented here. Once the 21 statements are provided, this
table will be completed with a status and one line of evidence per requirement.

| ID | Requirement | Status | Evidence |
|----|-------------|--------|----------|
| F1–F21 | _Pending the requirement list from the report_ | — | — |

## Roadmap status (verifiable from the repo)

| # | Area | Status | Evidence |
|---|------|--------|----------|
| 1 | Repo, docker-compose, Flask factory, auth hardening, audit log, Expo skeleton, CI | **Partial** — everything except CI-on-GitHub | `backend/tests/test_auth_register.py`, `test_auth_login.py`, `test_refresh_rotation.py`, `test_errors_audit.py`; `docker-compose.yml`. CI: `.github/workflows/ci.yml` exists in the working tree but is **not on GitHub** (the integration lacks the Workflows permission; add it in the GitHub web UI) |
| 2 | Users, entities, accounts, categories, seed; navigation, settings, theming | Done | `backend/tests/test_users.py` (incl. Phase 2 export/deletion tests), `test_entities.py`, `test_accounts.py`, `test_categories.py`, `test_seed.py`; `mobile/src/screens/settings/` (incl. Phase 2 privacy section) |
| 3 | Transactions CRUD, budgets, analytics, dashboard | Done | `backend/tests/test_transactions.py`, `test_budgets.py`, `test_stats.py`, `test_money.py`; `mobile/src/screens/HomeScreen.tsx` |
| 4 | CSV/Excel import + rollback, duplicate detection, bank provider sandbox | Done | `backend/tests/test_imports.py` (incl. Phase 1 duplicate & analyze tests), `test_bank.py` |
| 5 | Receipt OCR, matching, expense reports | Done | `backend/tests/test_receipts.py` (incl. Phase 3 TVA/confidence/draft tests), `test_reports.py`, `test_documents.py` (includes a real end-to-end Tesseract test, skipped when tesseract is absent) |
| 6 | Accounting (journal, statements, VAT, assets, exports) | Done | `backend/tests/test_accounting.py`, `test_assets.py` |
| 7 | ML categorization, notifications, branches, offline sync, admin, security hardening, docs | Done | `backend/tests/test_ml.py` (incl. Phase 4 detector/recommender unit tests), `test_insights.py` (Phase 4: auto-label/anomalies/recommendations endpoints, IDOR, audit), `test_notifications.py`, `test_branches.py`, `test_sync.py`, `test_admin.py` (incl. Phase 2 admin deletion tests), `test_security_headers.py`; `mobile/src/offline/readCache.ts` (Phase 5 offline read cache) + outbox; `mobile/src/screens/insights/` (Phase 4); `mobile/src/screens/branches/BranchMapScreen.tsx` (Phase 5 map); `docs/` |
| 8 | Security review & finalization | **Partial** | `test_config_security.py`, `test_rate_limit.py`, `test_security_headers.py`; pip-audit clean (2026-12-05). Remaining: npm audit, full doc-vs-code verification pass, final snapshot zip (planned Phase 6) |

## Quality gates (real runs, 2026-12-07)

| Gate | Command | Result |
|------|---------|--------|
| Backend tests | `.venv/bin/python -m pytest --cov=app --cov-report=term-missing` | **572 passed**, coverage **96 %** (2026-12-07, Phase 5; backend unchanged from Phase 4 — the phase is mobile-only, the suite re-verified) |
| Mobile tests | `npx jest` × 3 consecutive runs on the final code | **162 passed / 24 suites** each run (2026-12-07, Phase 5; +12 tests — `readCache.test.ts` (write-through, offline fallback, no-cache rethrow, server-error rethrow, clear, 200-key bound), `BranchMapScreen.test.tsx` (locate gate, tiles+pins html, filter, pin selection, offline stale path), `authStore.test.ts` (logout wipes the cache)) |
| TypeScript | `npx tsc --noEmit` | clean |
| ESLint | `npm run lint` | 0 errors, 1 warning (`react-hooks/incompatible-library` on `AccountFormScreen.tsx` — React Compiler skips React Hook Form components; informational, no action) |
| Prettier | `npm run format:check` | clean (Phase 5 formatted the new files after writing them) |
| Ruff | `.venv/bin/ruff check app tests` | All checks passed |
| Black | `.venv/bin/black --check app tests` | 139 files unchanged |
| mypy | `.venv/bin/mypy app` | Success: no issues in 109 source files |
| Bandit | `.venv/bin/bandit -r app` | 10 findings, **all severity Low** (unchanged since Phase 1 — none in Phase 5 files, which are TypeScript): 8× B105 false positives (error-code string constants like `"token_expired"`), 1× B101 type-narrowing `assert` (`repositories/notifications.py:112` — same upsert assert), 1× B311 seeded `random.Random` in the bank **sandbox** data generator (`services/bank_provider.py:111`). All reviewed; none are secrets or crypto misuse |
| pip-audit | `.venv/bin/pip-audit -r requirements.txt` | No known vulnerabilities |

## Known gaps (honest list)

- `.github/workflows/ci.yml` is not on GitHub: pushes under `.github/workflows/`
  fail with 403 (integration lacks the Workflows permission). Add the file via
  the GitHub web UI, or grant the permission.
- `mobile/package-lock.json` (717 KB) is not committed to GitHub (API-mediated
  push size limit); commit it from a local clone so CI installs are locked.
- The F1–F21 requirement table above is pending the report's requirement list.
- Phase 2 honest limitations: the deletion cascade is sequential (no
  multi-document transactions on standalone MongoDB) with per-collection
  counts returned and audited; the JSON export embeds GridFS **metadata**,
  not binary file contents (each file stays individually downloadable
  while the account exists).
- Phase 3 honest limitations: the scan `confidence` is a heuristic blend, not
  a calibrated probability; several distinct VAT rates on one receipt report
  no rate (only the summed amount); a confirm that loses the pending-state
  race after its transaction was created leaves that transaction unlinked
  (409 `receipt_draft_not_found`; one repository round-trip window).
- Phase 4 honest limitations: anomaly detection is a robust-statistics
  heuristic (median/MAD), not a trained model, with baselines built inside
  the scan window only; recommendations are deterministic rules, not
  learned preferences, and the overrun projection is a linear
  extrapolation; the Naive Bayes confidence is not calibrated (the 0.6
  auto-label bar is a tuned constant); recurring detection matches literal
  notes (no merchant field); auto-labeling updates `category_id` only.
- Phase 5 honest limitations: the offline cache is read-only stale data
  (writes still go through the outbox) and only the transactions list's
  **first page** is cached — deeper pages need network; cached payloads are
  served regardless of age (the banner shows the fetch date; 30-day-old
  entries are purged from storage, not refused); the map's raster tiles
  need network, so offline the canvas stays blank while pins keep their
  positions; the branch catalog remains sandbox demo data; the map is a
  minimal hand-rolled slippy map (no rotate/satellite, zoom levels 6-16).
- Planned later phases (not started): accounting completion, final
  hardening. (Import duplicate detection was delivered in Phase 1; account
  deletion/export and admin user deletion in Phase 2; OCR improvements —
  VAT, confidence, pending drafts — in Phase 3; ML insights — auto-labeling,
  anomaly detection, recommendations — in Phase 4; offline SQLite read
  cache + branch map in Phase 5.)

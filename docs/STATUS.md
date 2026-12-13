# FinSight — Requirements Status

> Last updated: 2026-12-12 (Phase 7 — cash-flow report: net flows of the
> treasury accounts, mean-based forecast, xlsx/PDF exports; API reference
> re-verified against the Flask url_map).
> Status legend: **Done** / **Partial** / **Not done**. "Evidence" names a file
> or test in this repository that substantiates the status. Only statuses that
> can be backed by the repo are claimed.

## Internship-report requirements (F1–F21)

The F1–F21 identifiers are defined in the written internship report, which is
**not part of this repository**. The wording below for F9–F12, F14 comes from
the Phase 6 task scope (accounting completion) and F10 from the Phase 7 task
scope (cash flow); each is backed by tests. The remaining identifiers stay
pending until the report's exact statements are provided — no other statuses
are invented.

| ID | Requirement | Status | Evidence |
|----|-------------|--------|----------|
| F9 | Journal-entry reversal (« extourne »): mirrored entry, atomic claim, two-way links, 409 if already reversed / on a reversal; journal list paginated with an « Extourner » action and reversed/reversal badges in the mobile app | **Done** (Phase 6) | `backend/tests/test_accounting.py::TestJournalReverse` (mirror/links/audit, 409 rules, IDOR, netting); `POST /journal-entries/<id>/reverse`; `mobile/src/screens/journal/JournalScreen.tsx` (« Extourner », badges, « Charger plus ») + `JournalScreen.test.tsx` |
| F10 | Cash-flow report: monthly net flows of the cash/bank ledger accounts over the last 6 complete months with opening/closing balances, plus a simple forecast for the current month (arithmetic mean of the net flows — method stated in docs and UI), xlsx/PDF export and a mobile screen section | **Done** (Phase 7) | `backend/tests/test_cash_flow.py` (14 tests: flows/opening-closing chain, mean rounding 232/6 → 38.667, transfer netting, reference-month exclusion, year boundary, extourne netting, IDOR, validation, xlsx/pdf content + audit); `GET /accounting/cash-flow{,.xlsx,.pdf}`; `AccountingScreen.tsx` « Trésorerie » section + tests; method stated in `forecast.method`/label, both exports and the UI |
| F11 | VAT: signed aggregation (a reversal deducts VAT in the quarter of the reversal) and configurable rates (default 7/13/19, 1–8 whole-number rates per user, new entries validated against them) | **Done** (Phase 6) | `test_reversal_nets_vat_through_the_signed_aggregation` (T1 +19, T4 −19); `test_accounting.py::TestVatRates` (defaults, update+audit, entry validation, historical rates, bounds, per-user isolation); `vat_settings` collection + `PUT /accounting/vat/rates`; rates editor in `AccountingScreen.tsx` |
| F12 | Trial balance (« balance générale ») as of a month end with totals and the debit = credit check, Excel export | **Done** (Phase 6) | `GET /accounting/trial-balance` + `trial-balance.xlsx`; `test_accounting.py::TestTrialBalance` (all 13 accounts incl. zero rows, totals 1345/1345, month window, xlsx, user scoping); `AccountingScreen.tsx` balance section |
| F14 | Accounting exports: Excel workbooks and printable PDFs (reportlab) of the balance sheet, income statement and VAT summary | **Done** (Phase 6) | `GET /accounting/{balance-sheet,income-statement,vat}.pdf`; `test_accounting.py::TestPdfExports` (magic bytes, French content decoded from the streams, audit `accounting.export` format=pdf, 401/422); PDF buttons in `AccountingScreen.tsx` |
| F1–F8, F13, F15–F21 | _Pending the requirement list from the report_ | — | — |

## Roadmap status (verifiable from the repo)

| # | Area | Status | Evidence |
|---|------|--------|----------|
| 1 | Repo, docker-compose, Flask factory, auth hardening, audit log, Expo skeleton, CI | **Partial** — everything except CI-on-GitHub | `backend/tests/test_auth_register.py`, `test_auth_login.py`, `test_refresh_rotation.py`, `test_errors_audit.py`; `docker-compose.yml`. CI: `.github/workflows/ci.yml` exists in the working tree but is **not on GitHub** (the integration lacks the Workflows permission; add it in the GitHub web UI) |
| 2 | Users, entities, accounts, categories, seed; navigation, settings, theming | Done | `backend/tests/test_users.py` (incl. Phase 2 export/deletion tests), `test_entities.py`, `test_accounts.py`, `test_categories.py`, `test_seed.py`; `mobile/src/screens/settings/` (incl. Phase 2 privacy section) |
| 3 | Transactions CRUD, budgets, analytics, dashboard | Done | `backend/tests/test_transactions.py`, `test_budgets.py`, `test_stats.py`, `test_money.py`; `mobile/src/screens/HomeScreen.tsx` |
| 4 | CSV/Excel import + rollback, duplicate detection, bank provider sandbox | Done | `backend/tests/test_imports.py` (incl. Phase 1 duplicate & analyze tests), `test_bank.py` |
| 5 | Receipt OCR, matching, expense reports | Done | `backend/tests/test_receipts.py` (incl. Phase 3 TVA/confidence/draft tests), `test_reports.py`, `test_documents.py` (includes a real end-to-end Tesseract test, skipped when tesseract is absent) |
| 6 | Accounting (journal, statements, VAT, assets, exports) | Done | `backend/tests/test_accounting.py` (incl. Phase 6 extournes, signed VAT, trial balance, VAT rates, PDF), `test_cash_flow.py` (Phase 7), `test_assets.py` |
| 7 | ML categorization, notifications, branches, offline sync, admin, security hardening, docs | Done | `backend/tests/test_ml.py` (incl. Phase 4 detector/recommender unit tests), `test_insights.py` (Phase 4: auto-label/anomalies/recommendations endpoints, IDOR, audit), `test_notifications.py`, `test_branches.py`, `test_sync.py`, `test_admin.py` (incl. Phase 2 admin deletion tests), `test_security_headers.py`; `mobile/src/offline/readCache.ts` (Phase 5 offline read cache) + outbox; `mobile/src/screens/insights/` (Phase 4); `mobile/src/screens/branches/BranchMapScreen.tsx` (Phase 5 map); `docs/` |
| 8 | Security review & finalization | **Partial** | `test_config_security.py`, `test_rate_limit.py`, `test_security_headers.py`; pip-audit clean (2026-12-12). Remaining: npm audit, final snapshot zip (planned next phase). The full doc-vs-code verification pass of `docs/API.md` against the Flask `url_map` was re-run on 2026-12-12 (Phase 7): all routes documented match; the previously undocumented `GET /receipts/<id>/scan` is now in the reference |

## Quality gates (real runs, 2026-12-12, Phase 7)

| Gate | Command | Result |
|------|---------|--------|
| Backend tests | `.venv/bin/python -m pytest --cov=app --cov-report=term-missing` | **611 passed**, coverage **96 %** (2026-12-12, Phase 7; +14 over Phase 6's 597 — `tests/test_cash_flow.py`: net flows / opening-closing chain, mean forecast rounding (232/6 → 38.667), internal-transfer netting, reference-month exclusion, year-boundary window, extourne netting, empty book, IDOR, default month, validation, auth, xlsx/pdf content and audit) |
| Mobile tests | `npx jest` × 3 consecutive runs on the final code | **171 passed / 24 suites** each run (2026-12-12, Phase 7; +2 — AccountingScreen: the « Trésorerie » section with the six monthly flows, totals, forecast and the method line; the Excel export for the current month) |
| TypeScript | `npx tsc --noEmit` | clean |
| ESLint | `npm run lint` | 0 errors, 1 warning (`react-hooks/incompatible-library` on `AccountFormScreen.tsx` — unchanged since Phase 1) |
| Prettier | `npm run format:check` | clean |
| Ruff | `.venv/bin/ruff check app tests` | All checks passed |
| Black | `.venv/bin/black --check app tests` | 141 files unchanged |
| mypy | `.venv/bin/mypy app` | Success: no issues in 110 source files |
| Bandit | `.venv/bin/bandit -r app` | 10 findings, **all severity Low** (unchanged since Phase 1 — none in Phase 7 files): 8× B105 false positives (error-code string constants like `"token_expired"`), 1× B101 type-narrowing `assert` (`repositories/notifications.py:112` — same upsert assert), 1× B311 seeded `random.Random` in the bank **sandbox** data generator (`services/bank_provider.py:111`). All reviewed; none are secrets or crypto misuse |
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
- Phase 6 honest limitations: a reversal that loses its race deletes its
  mirror as compensation (insert-then-claim), but a reader hitting the
  database in that sub-second window could see the mirror before it is
  deleted — the net accounting effect is identical either way; the
  mobile « Extourner » action books the reversal at today's date (the
  optional date/reference/note body is API-level); the trial balance
  shows debit/credit sums only (no signed balance column); PDF exports
  use the reportlab default fonts (accented French text renders, but the
  fonts are not embedded).
- Phase 7 honest limitations: the forecast is the plain arithmetic mean of
  the six net flows — no seasonality, no trend, no confidence interval
  (the method is stated in the payload, the exports and the UI so it is
  never mistaken for a projection model); the report counts 531/532
  (class 5) only — treasury-like items parked on other accounts (e.g. a
  supplier advance on 401) are outside the window; the per-month rows are
  computed with one MongoDB aggregation over the window plus one
  open-ended balance query, so the numbers always agree with the journal
  but the two queries are not a single snapshot (same sub-second window
  as every other statement).
- Planned later phases (not started): final hardening. (Import duplicate
  detection was delivered in Phase 1; account deletion/export and admin
  user deletion in Phase 2; OCR improvements — VAT, confidence, pending
  drafts — in Phase 3; ML insights — auto-labeling, anomaly detection,
  recommendations — in Phase 4; offline SQLite read cache + branch map in
  Phase 5; extournes, signed VAT, trial balance, configurable VAT rates
  and PDF exports in Phase 6; the cash-flow report and its forecast in
  Phase 7.)

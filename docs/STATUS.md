# FinSight — project status

_State of this tree: `main` (phase 6) plus the feature patches tasks 7, 8, 9, 10 and 11 and the cash-flow patch
merged together (see `CHANGELOG.md`). Verified on 2026-12-22 against a real MongoDB 8.3._

## Delivered features (one honest line each)

- **Core (sprints 1–8, phases 0–6)** — hardened authentication, transactions, categories,
  budgets, dashboard statistics, imports (CSV/Excel with duplicate detection and rollback),
  bank sandbox, document archive (GridFS), receipt scan (OpenCV + Tesseract) with VAT,
  confidence and pending drafts, double-entry accounting (reversals, trial balance, VAT with
  configurable rates, Excel/PDF exports), assets, admin console, account export/deletion,
  ML insights (category suggestion, anomalies, recommendations), offline outbox and read cache.
- **Expense reports (task 7)** — `expense_reports` with draft/submitted/approved/rejected
  workflow, server-side totals, admin-only approval, PDF export.
- **Anomaly notifications + financial assistant (task 8)** — in-app alert when a new expense is
  flagged by the median/MAD detector; `POST /assistant/ask` with five structured questions
  answered from templates (no external LLM).
- **Personal/professional scope (task 9)** — optional `scope` on transactions; per-user
  scikit-learn TF-IDF + LogisticRegression model with a cold-start dataset and rule fallback;
  suggest / retrain / metrics endpoints.
- **Geolocated expenses (task 10)** — optional latitude/longitude on transactions, location
  capture in the form, Leaflet/OpenStreetMap map screen with period and category filters.
- **Cash-flow report and forecast (phase 7)** — `GET /accounting/cash-flow` (+ `.xlsx`, `.pdf`): net flows of the cash/bank accounts over the 6 complete months before the reference month, opening/closing balances, forecast = arithmetic mean of the net flows; accounting-screen section.
- **Search and document tags (task 11)** — accent/case-insensitive `q` search on transaction
  notes; document tags, retention flag, search and filters.

## Quality gates (this merged tree)

| Gate | Result |
|---|---|
| Backend `pytest` | **811 passed** (801 on the tasks 7–11 tree, run in three batches, coverage **96 %** of 7,606 statements; +10 cash-flow tests run afterwards), real MongoDB 8.3 |
| Mobile `jest` | **224 passed / 30 suites**, three consecutive runs |
| `tsc` / `eslint` / `prettier` | clean / 0 errors, 1 pre-existing warning / clean |
| `ruff` / `black` / `mypy` | clean / 159 files unchanged / no issues in 124 files |
| `bandit -r app` | 10 findings, all Low (`-ll` exits 0) |
| `pip-audit` | 1 finding: pillow 13.0.0 (CVE-2026-137940), no fixed version listed by the tool |

## Known gaps (not delivered)

- Push notifications (a separate patch exists but was **not merged**: it conflicts with the
  notification settings of task 8 and its verification log was incomplete).
- Accounting per company; journal entries generated from
  transactions; scan preprocessing beyond Otsu; merchant fuzzy matching; offline conflict
  handling with versioning.
- Anomaly detection is a median/MAD rule, recommendations are fixed rules.
- The CI workflow (`.github/workflows/ci.yml`) is not in the repository and `mobile/package-lock.json`
  is not committed.
- The combined tree was assembled by hand-merging five independently built patches; the
  gates above ran on the merged result, but no feature-interaction tests were added.

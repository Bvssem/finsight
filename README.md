# FinSight

**Plateforme intelligente d'analyse financière et de comptabilité — mobile (React Native / Expo) + API (Flask / MongoDB).**
Personal & professional financial analysis and accounting platform: mobile app (French UI) + REST API, default currency TND (3 decimals), EUR/USD supported.

> 4th-year cybersecurity engineering internship project — 8 sprints, security-first (see `THREAT_MODEL.md` and `SECURITY.md`, delivered in the hardening sprint).

## Stack

| Layer | Technology |
| --- | --- |
| Mobile | React Native (Expo SDK 58, managed workflow, TypeScript), React Navigation 7, TanStack Query 5, react-hook-form + zod 4, react-native-gifted-charts |
| API | Python 3.11+ / Flask (application factory + blueprints), Pydantic 2, flask-jwt-extended, Flask-Limiter, Flask-Talisman, Flask-CORS, flasgger (OpenAPI), argon2-cffi |
| Database | MongoDB 7 (PyMongo) with JSON-schema validators, indexes and GridFS (documents, from Sprint 5) |
| Security | Argon2id passwords (NIST SP 800-63B policy), JWT access 15 min + refresh 7 days with rotation & revocation list, rate limiting, progressive lockout, audit logs, security headers, uniform error envelope |
| AI/ML (Sprints 5–7) | OpenCV + Tesseract OCR (local only), scikit-learn (labeling, anomaly detection, recommendations) |
| Exports (Sprint 6) | openpyxl (Excel), reportlab (PDF) |
| Tooling | Docker + docker-compose, pytest (80%+ coverage on services), Jest + React Native Testing Library, Ruff/Black/ESLint/Prettier, GitHub Actions CI |

## Quick start (under 10 minutes)

### 1. Backend (Docker)

```bash
cp .env.example .env
# Generate the required JWT secret (the API refuses to start without it):
printf 'JWT_SECRET_KEY=%s\n' "$(openssl rand -hex 32)" >> .env   # or edit .env manually

docker compose up --build
# API:      http://localhost:8000
# Health:   http://localhost:8000/api/v1/health
# Swagger:  http://localhost:8000/apidocs
# Mongo:    mongodb://localhost:27017 (localhost-only binding)
# Optional Mongo admin UI: docker compose --profile tools up
```

### 2. Mobile (Expo)

```bash
cd mobile
npm install
npx expo start
```

- Scan the QR code with **Expo Go** (Android/iOS).
- **Physical device:** set `extra.apiUrl` in `mobile/app.json` to `http://<your-LAN-IP>:8000` (phone and computer on the same Wi-Fi), then restart `npx expo start`.
- **Android emulator:** `http://10.0.2.2:8000` works out of the box (`http://localhost:8000` is the default).
- Production builds must use **HTTPS only** (see the reverse-proxy example in the hardening sprint).

### 3. Demo account

The seed script (demo user + admin, categories, sample transactions) lands in **Sprint 2**. Until then, create an account from the app ("Créer un compte"): any password with **12+ characters** that is not a common one (e.g. `MonMotDePasse123`).

## Development without Docker

```bash
make install          # backend venv + tools + mobile deps
make test-mongo       # disposable local MongoDB for tests (downloads once)
make test-backend     # pytest + coverage
make test-mobile      # jest
make lint             # ruff + black + eslint + tsc
make run-api          # flask dev server (reads .env)
```

## Repository layout

```
backend/
  app/            # Flask app: api (routes) -> services -> repositories -> db
    api/v1/       # versioned REST endpoints (+ flasgger docs)
    core/         # errors, passwords (argon2id), tokens, http helpers
    db/           # Mongo connection, JSON-schema validators, indexes
  tests/          # pytest suite (auth, lockout, rotation, errors, audit, rate limits)
  scripts/        # start_test_mongo.mjs (disposable MongoDB for tests)
mobile/
  src/api/        # centralized client with token refresh interceptor
  src/stores/     # zustand auth store (tokens in expo-secure-store)
  src/screens/    # French UI screens
  src/offline/    # outbox queue (SQLite) + sync worker (Sprint 8)
  src/theme/      # light/dark palettes
docs/             # ARCHITECTURE, API, THREAT_MODEL, SECURITY, TESTING, USER_MANUAL_FR, DEPLOYMENT
.github/workflows/ci.yml
docker-compose.yml
```

## Security highlights (audit-driven)

- Secrets only from environment variables; the API **refuses to start** without a 32+ character `JWT_SECRET_KEY` (`.env.example` only, no fallbacks).
- Argon2id (t=3, m=64 MiB) password hashing; policy per NIST SP 800-63B (min 12 chars, common-password deny-list, no composition rules).
- Access tokens 15 min / refresh 7 days, **rotation on every refresh**, refresh tokens stored **hashed**, replay of a revoked refresh token revokes **all** user sessions.
- Rate limiting on login/register/refresh + **progressive account lockout** (15 min doubling to 24 h).
- Uniform error envelope `{"error":{"code","message"}}` — no stack traces.
- Audit log (register, login success/failure/lockout, logout, security events) with no credentials ever persisted.
- CORS allow-list, CSP/HSTS/XFO/XCTO/Referrer-Policy headers, non-root Docker image.
- Mobile: tokens in `expo-secure-store` (never AsyncStorage), HTTPS-only in production.

## Test coverage

- Backend: `pytest --cov=app --cov-fail-under=80` — **572 tests, 96 % overall** (services 91–100 %; counts as of Phase 5, which was mobile-only).
- Mobile: Jest + React Native Testing Library — **162 tests** (screens, store, API client refresh flow, offline outbox + read cache, branch map).

## Sprint 8 — Intelligence, notifications, hors-ligne, administration

- **ML (catégorisation)** : classifieur Naive Bayes par utilisateur sur les notes de transactions (sans dépendance, espace log, lissage de Laplace) — suggestions dans le formulaire mobile avec confiance en %.
- **Notifications** : alertes de budget (seuil puis dépassement) dédupliquées par `(budget, mois, niveau)` ; centre de notifications, préférences par utilisateur.
- **Agences & distributeurs** : localisateur du catalogue démo (banque sandbox) — distance haversine, filtre, ouverture dans Plans.
- **Synchronisation hors ligne** : outbox SQLite mobile + API `sync/push` idempotente (`client_uuid` unique partiel) et `sync/pull` par curseur `updated_at`.
- **Console d'administration** : statistiques plateforme, gestion des rôles/activation (garde vérifiée en base), journal d'audit paginé.
- **Durcissement** : `Cache-Control: no-store` sur toutes les réponses `/api/` (succès + erreurs), garde `admin_required`, suite de tests de sécurité dédiée.
- **Documentation complète** : `docs/ARCHITECTURE.md`, `docs/API.md`, `docs/THREAT_MODEL.md`, `docs/SECURITY.md`, `docs/TESTING.md`, `docs/USER_MANUAL_FR.md`, `docs/DEPLOYMENT.md`.

## Roadmap (8 sprints)

1. ✅ Repo, docker-compose, Flask factory, auth hardening, audit log, Expo skeleton (login/register), CI
2. ✅ Users, entities, accounts, categories, seed; navigation, settings, theming
3. ✅ Transactions CRUD, budgets, analytics, dashboard charts
4. ✅ CSV/Excel import (history + rollback), bank provider interface + sandbox
5. ✅ Receipt OCR (OpenCV + Tesseract), matching, expense reports — GridFS archive (Sprint 5), OCR + reports (Sprint 6)
6. ✅ Accounting (double-entry, assets, balance sheet, income statement, VAT), Excel/PDF exports
7. ✅ ML smart categorization (Naive Bayes per user), notifications (budget alerts), branch/ATM locator, offline sync (idempotent outbox), admin console, security hardening (no-store cache policy, DB-verified admin guard), full docs (`docs/`)
8. ✅ Security review & finalization: 572 backend tests (96 %), 162 mobile tests, full documentation set

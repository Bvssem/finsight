# FinSight — developer shortcuts (backend venv expected at backend/.venv).
.PHONY: help install up down logs test-mongo test-backend test-mobile test lint fmt audit seed run-api

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## .*$$' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  \033[36m%-16s\033[0m %s\n", $$1, $$2}'

install: ## Install backend + mobile dependencies
	cd backend && python3 -m venv .venv && .venv/bin/pip install -r requirements-dev.txt
	cd backend/scripts && npm install
	cd mobile && npm install

up: ## Start the stack (mongo + api) with docker compose
	docker compose up --build -d

down: ## Stop the stack
	docker compose down

logs: ## Follow API logs
	docker compose logs -f api

# --- Local test MongoDB (no Docker needed) ---
test-mongo: ## Start a disposable MongoDB for backend tests (background)
	@mkdir -p .cache/mongodb-binaries
	@MONGOMS_DOWNLOAD_DIR=$(CURDIR)/.cache/mongodb-binaries node backend/scripts/start_test_mongo.mjs & \
	echo "test-mongo starting on mongodb://127.0.0.1:27017 (first run downloads the binary)"

kill-mongo: ## Stop the disposable test MongoDB
	@pkill -f start_test_mongo.mjs || true

# --- Tests ---
test-backend: ## Run backend tests (requires MongoDB: make test-mongo or docker compose up mongo)
	cd backend && .venv/bin/python -m pytest --cov=app --cov-report=term-missing

test-mobile: ## Run mobile tests
	cd mobile && npm test

test: test-backend test-mobile ## Run all tests

# --- Quality ---
lint: ## Ruff + Black + ESLint + TypeScript checks
	cd backend && .venv/bin/ruff check app tests && .venv/bin/black --check app tests
	cd mobile && npm run lint && npm run typecheck

fmt: ## Auto-format backend (black) and mobile (prettier)
	cd backend && .venv/bin/black app tests && .venv/bin/ruff check --fix app tests
	cd mobile && npm run format

audit: ## Dependency vulnerability scan (pip-audit)
	cd backend && .venv/bin/pip-audit -r requirements.txt

run-api: ## Run the API locally (development; needs MONGO_URI reachable)
	cd backend && APP_ENV=development .venv/bin/flask --app wsgi:app run --debug --port 8000

seed: ## Seed demo data (available from Sprint 2)
	@echo "Seed script lands in Sprint 2."

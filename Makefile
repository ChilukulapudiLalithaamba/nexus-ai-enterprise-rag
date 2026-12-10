# NEXUS AI — developer commands.
# `make` is optional. Every target has a Windows PowerShell equivalent in
# README.md ("Local development on Windows").

PYTHON ?= .venv/bin/python
PYTEST_ARGS ?= -q

.PHONY: help install install-frontend api frontend test test-unit test-integration \
        lint format typecheck check migrate revision downgrade seed clean

help:
	@echo "install          Create .venv and install Python dependencies"
	@echo "install-frontend Install Next.js dependencies"
	@echo "api              Run the API gateway on http://127.0.0.1:8000"
	@echo "frontend         Run the Next.js app on http://localhost:3000"
	@echo "test             Run the full pytest suite"
	@echo "lint / format    Ruff lint / auto-fix"
	@echo "typecheck        mypy (backend) and tsc (frontend)"
	@echo "check            lint + typecheck + tests (CI equivalent)"
	@echo "migrate          Apply Alembic migrations"
	@echo "revision         Autogenerate a migration (m=\"message\")"
	@echo "seed             Create a demo organization and evaluate the seed corpus"

install:
	python -m venv .venv
	$(PYTHON) -m pip install --upgrade pip
	$(PYTHON) -m pip install -r requirements-dev.txt

install-frontend:
	cd apps/frontend && npm install

api:
	$(PYTHON) scripts/dev_api.py

frontend:
	cd apps/frontend && npm run dev

test:
	$(PYTHON) -m pytest $(PYTEST_ARGS)

test-unit:
	$(PYTHON) -m pytest tests/unit $(PYTEST_ARGS)

test-integration:
	$(PYTHON) -m pytest tests/integration tests/security $(PYTEST_ARGS)

lint:
	$(PYTHON) -m ruff check packages services tests scripts

format:
	$(PYTHON) -m ruff check --fix packages services tests scripts
	$(PYTHON) -m ruff format packages services tests scripts

typecheck:
	$(PYTHON) -m mypy packages services
	cd apps/frontend && npm run typecheck

check: lint typecheck test
	cd apps/frontend && npm run lint

migrate:
	$(PYTHON) -m alembic upgrade head

revision:
	$(PYTHON) -m alembic revision --autogenerate -m "$(m)"

downgrade:
	$(PYTHON) -m alembic downgrade -1

seed:
	$(PYTHON) scripts/seed_demo.py

clean:
	rm -rf .pytest_cache .ruff_cache .mypy_cache .coverage htmlcov
	find . -name "__pycache__" -type d -prune -exec rm -rf {} +

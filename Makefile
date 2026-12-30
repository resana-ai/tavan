# The same interface in every Resana repository (handbook §5). `make help` lists the targets.
.DEFAULT_GOAL := help
.PHONY: help install dev down seed-demo token lint format test test-unit test-integration e2e \
        openapi api-types events chart images diagrams media media-capture media-stack docs config-table clean

MIRROR ?= docker.io
export MIRROR

help: ## list the targets
	@grep -hE '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F ':.*## ' '{printf "  \033[36m%-18s\033[0m %s\n", $$1, $$2}'

install: ## install Python and JavaScript dependencies from the lockfiles
	uv sync --locked --all-packages
	pnpm install --frozen-lockfile

dev: ## run the full stack locally (web :3700, player :3710, API :8700, dev identity :8790)
	uv run python scripts/gen_dev_env.py
	docker compose up --build --watch

down: ## stop the stack and drop its volumes
	docker compose down --volumes --remove-orphans

seed-demo: ## load fictional Persian demo data into the running stack
	docker compose run --rm seed

token: ## print an access token for a demo persona: make token PERSONA=admin
	@./scripts/dev-token.sh $(or $(PERSONA),admin)

lint: ## lint and type-check everything
	uv run ruff check . && uv run ruff format --check . && uv run mypy apps packages scripts
	pnpm format:check && pnpm -r lint && pnpm -r typecheck

format: ## format Python and TypeScript
	uv run ruff check --fix . && uv run ruff format .
	pnpm format

test: ## unit + integration + contract tests (needs Docker for Testcontainers)
	uv run pytest --cov
	pnpm -r test

test-unit: ## fast tests only, no Docker
	uv run pytest -m "not integration and not contract"
	pnpm -r test

test-integration: ## API tests against a real PostgreSQL 18
	uv run pytest -m integration

e2e: ## end-to-end and accessibility checks of both web apps against the compose stack with demo data
	uv run python scripts/gen_dev_env.py
	docker compose up --build --detach --wait && docker compose run --rm seed
	pnpm --filter web e2e --project=desktop-fa --project=mobile-fa --project=desktop-en
	BASE_URL=http://localhost:3710 API_URL=http://localhost:8700 OIDC_URL=http://localhost:8790 \
	  pnpm --filter player e2e --project=desktop-fa --project=mobile-fa --project=desktop-en

openapi: ## export the OpenAPI document and regenerate the typed web client
	uv run python -m tavan_api.export_openapi > contracts/openapi/tavan-api.json
	$(MAKE) api-types

api-types:
	pnpm --filter web api:types

events: ## export the JSON Schema of every published event into contracts/events/
	uv run python -m tavan_api.events.catalog contracts/events

chart: ## lint and validate the Helm chart
	helm dependency build deploy/helm/tavan
	helm lint deploy/helm/tavan --strict
	helm template tavan deploy/helm/tavan | kubeconform -strict -summary -kubernetes-version 1.37.0 \
	  -schema-location default \
	  -schema-location 'https://raw.githubusercontent.com/datreeio/CRDs-catalog/main/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json'

images: ## build every image for the local platform
	docker buildx bake --set '*.platform=' --load

diagrams: ## check the inline Mermaid architecture diagrams in the README
	@grep -q '^```mermaid' README.md

media: ## build the public apps and capture anonymous English screens in docs/media/public-en
	pnpm --filter web build
	pnpm --filter player build
	$(MAKE) media-capture

media-capture: ## capture the current production builds in a fresh browser
	pnpm --filter web exec playwright test e2e/public-demo.spec.ts --project=demo --workers=1

media-stack: ## optional signed-in employer and candidate journey on a seeded local stack
	pnpm --filter web exec playwright test e2e/demo.spec.ts --project=demo --workers=1

config-table: ## regenerate docs/configuration.md from Settings
	uv run python scripts/config_table.py --write

docs: diagrams media config-table ## all generated documentation

clean: ## remove build output and caches
	rm -rf .pytest_cache .mypy_cache .ruff_cache .hypothesis .coverage coverage.xml \
	  apps/*/.next apps/*/coverage apps/*/playwright-report apps/*/test-results deploy/helm/*/charts

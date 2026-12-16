.DEFAULT_GOAL := help
.PHONY: help init doctor up down logs ps pull-model health bench web-install web-dev test-ai

# Defaults to OLLAMA_MODEL from .env. Override: make pull-model MODEL=llama3.2:3b
MODEL ?= $(or $(shell grep -s '^OLLAMA_MODEL=' .env | cut -d= -f2),llama3.2:1b)

help: ## Show this help
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN {FS = ":.*?## "}; {printf "  %-14s %s\n", $$1, $$2}'

init: ## Create .env and apps/web/.env.local with generated secrets
	@./scripts/init-env.sh

doctor: ## Check RAM, disk, ports and required tools
	@./scripts/doctor.sh

up: ## Build and start postgres, ollama and the AI service
	docker compose up -d --build

down: ## Stop the stack (data and models are kept)
	docker compose down

logs: ## Follow logs from all services
	docker compose logs -f --tail=100

ps: ## Show service status and health
	docker compose ps

pull-model: ## Download the Ollama model into the ollama container
	docker compose exec ollama ollama pull $(MODEL)

health: ## Print the AI service readiness report
	@curl -sS http://localhost:8000/health/ready | python3 -m json.tool

bench: ## Measure first-token time and tokens/s (ARGS="--runs 5")
	@python3 scripts/bench_chat.py $(ARGS)

web-install: ## Install web dependencies
	cd apps/web && npm install

web-dev: ## Run the Next.js dev server on http://localhost:3000
	cd apps/web && npm run dev

test-ai: ## Run AI service tests (database tests run if Postgres is up)
	cd services/ai && python3 -m venv .venv && .venv/bin/pip install -q -r requirements-dev.txt && TEST_DATABASE_URL="$$(../../scripts/test-db-url.sh)" .venv/bin/pytest -q

SHELL := /bin/bash
COMPOSE := docker compose -f infra/docker-compose.yml --env-file .env

.PHONY: help up down logs ps build api-shell migrate migrate-create downgrade seed test test-api test-web test-fuzz lint format gen-api clean

help:
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-18s %s\n", $$1, $$2}'

up: ## Поднять весь dev-стек (api + web + postgres + redis + mailhog)
	$(COMPOSE) up -d --build
	@echo "API:    http://localhost:8000/docs"
	@echo "Web:    http://localhost:5173"
	@echo "Mail:   http://localhost:8025"

down: ## Остановить и удалить контейнеры
	$(COMPOSE) down

logs: ## Логи api в фолловинге
	$(COMPOSE) logs -f api

ps: ## Статус контейнеров
	$(COMPOSE) ps

build: ## Пересобрать образы без поднятия
	$(COMPOSE) build

api-shell: ## Bash в контейнере api
	$(COMPOSE) exec api bash

migrate: ## Применить миграции
	$(COMPOSE) exec api alembic upgrade head

migrate-create: ## Создать миграцию: make migrate-create m="add_audit_log"
	$(COMPOSE) exec api alembic revision --autogenerate -m "$(m)"

downgrade: ## Откатить одну миграцию
	$(COMPOSE) exec api alembic downgrade -1

seed: ## Засеять тестовые данные
	$(COMPOSE) exec api python -m app.seed

test: test-api test-web ## Запустить все тесты

test-api: ## Pytest backend (unit + integration + api)
	$(COMPOSE) exec api pytest -q tests/unit tests/integration tests/api

test-fuzz: ## Schemathesis по OpenAPI + WS-фаззер (см. раздел 5)
	$(COMPOSE) exec api pytest -q tests/fuzz

test-web: ## Vitest + Playwright
	pnpm --filter @whiteboard/web test
	pnpm --filter @whiteboard/web e2e

lint: ## Линтеры по всему монорепо
	$(COMPOSE) exec api ruff check .
	$(COMPOSE) exec api mypy app
	pnpm -r --if-present lint

format: ## Форматтеры
	$(COMPOSE) exec api ruff format .
	pnpm -r --if-present format

gen-api: ## Сгенерировать TS-типы из OpenAPI
	pnpm --filter @whiteboard/web gen:api

clean: ## Удалить контейнеры, тома, кэши
	$(COMPOSE) down -v
	rm -rf apps/api/.pytest_cache apps/api/.ruff_cache apps/api/.mypy_cache apps/web/node_modules apps/web/dist
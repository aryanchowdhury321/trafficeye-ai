.PHONY: dev test lint seed migrate create-admin train-plate train-helmet

dev:
	docker compose up --build

dev-gpu:
	docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build

migrate:
	cd backend && alembic upgrade head

create-admin:
	python scripts/create_admin.py

seed:
	python scripts/seed_demo.py

test:
	cd backend && pytest
	cd ai_engine && pytest
	cd frontend && npm test

lint:
	cd backend && ruff check app tests && black --check app tests && mypy app
	cd ai_engine && ruff check trafficeye tests && black --check trafficeye tests && mypy trafficeye
	cd frontend && npm run lint && npm run typecheck

train-plate:
	python -m ai_engine.training.train_plate

train-helmet:
	python -m ai_engine.training.train_helmet

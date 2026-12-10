.PHONY: up down migrate seed test lint format

up:
	docker compose up -d --build

down:
	docker compose down

migrate:
	docker compose exec app python manage.py migrate

seed:
	docker compose exec app python manage.py seed

superuser:
	docker compose exec app python manage.py createsuperuser

test:
	docker compose exec app pytest --cov=products

lint:
	uv run ruff check . && uv run ruff format --check .

format:
	uv run ruff format . && uv run ruff check --fix .
.PHONY: up down logs test migrate
up:
	docker compose up --build -d
down:
	docker compose down
logs:
	docker compose logs -f --tail=200
test:
	pytest -q
migrate:
	alembic upgrade head

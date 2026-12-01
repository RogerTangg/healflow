.PHONY: install dev-sandbox dev-backend dev-frontend test lint

install:
	cd backend && uv sync && uv run playwright install chromium
	cd frontend && pnpm install
	cd sandbox-site && pnpm install

dev-sandbox:   ## Sandbox target site on :5180
	cd sandbox-site && pnpm dev

dev-backend:   ## FastAPI on :8000
	cd backend && uv run fastapi dev --port 8000

dev-frontend:  ## Dashboard on :3000
	cd frontend && pnpm dev

test:
	cd backend && uv run pytest -q

lint:
	cd backend && uv run ruff check && uv run ruff format --check
	cd frontend && pnpm lint
	cd sandbox-site && pnpm lint

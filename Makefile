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

# --- Benchmarks (Phase 5). Needs the sandbox on :5180 and ANTHROPIC_API_KEY in backend/.env ---
BENCH = cd backend && uv run --group bench python -m

.PHONY: bench-exp1 bench-exp2 bench-exp2-haiku bench-exp3 bench-charts

bench-exp1:        ## Context compression (no LLM, free)
	$(BENCH) benchmarks.exp1_compression

bench-exp2:        ## Redesign survival + Auto-Patch, Opus (resumable; capped)
	$(BENCH) benchmarks.exp2_survival --repeats 5 --budget-usd 5

bench-exp2-haiku:  ## Same, healing with Haiku 5.5
	$(BENCH) benchmarks.exp2_survival --model haiku --repeats 5 --budget-usd 1

bench-exp3:        ## LLM-only baseline, Opus + Haiku (resumable; capped)
	$(BENCH) benchmarks.exp3_cost --models opus,haiku --repeats 5 --budget-usd 7

bench-charts:      ## Summary CSVs + PNG/SVG charts from the logs
	$(BENCH) benchmarks.charts

# --- Docker ---
.PHONY: up down

up:     ## Whole stack in containers (dashboard :3000, API :8000, sandbox :5180)
	docker compose up --build

down:
	docker compose down

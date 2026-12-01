<div align="center">

# HealFlow

**Self-healing browser automation via a distilled accessibility tree**

[![CI](https://github.com/RogerTangg/healflow/actions/workflows/ci.yml/badge.svg)](https://github.com/RogerTangg/healflow/actions/workflows/ci.yml)

[繁體中文](README.md) · English

</div>

![HealFlow dashboard: after the V3 redesign, Claude picks the "Recipient name" field and heals the step](docs/images/dashboard.en.png)

When a site is redesigned, the hard-coded selectors in Playwright or Selenium scripts break. LLM-driven browser agents survive redesigns, but pay tokens and inference latency on every single run.

HealFlow combines the two: **it replays selectors at zero LLM cost (Fast Path); only when a selector breaks does it distill the page into a compact accessibility tree and ask Claude to locate the element (Healing Path), then writes a new stable selector back (Auto-Patch)** so the next run is back on the Fast Path.

## Results at a glance

10 standard tasks × 3 sandbox versions (V1 baseline, V2 DOM refactor, V3 UI redesign), 5 repeats each.

| | Plain Playwright | HealFlow, first run after a redesign | After Auto-Patch |
|---|---|---|---|
| Task success on V2 / V3 | **0%** | **100%** | **100%** |
| Wall time for all 10 tasks | ~22 s (fails at step 1) | ~230 s | **10.8 s** |
| Claude cost (Opus 5.5) | — | $0.316 | **$0** |

- **Context compression:** the distilled AXTree is 81–92% smaller than raw HTML on the sandbox, 96% on GitHub, 92% on Wikipedia.
- **vs. an LLM-only agent:** over 50 runs after a redesign, an LLM-only agent (Opus 5.5) costs **$15.66**; HealFlow costs **$0.32**.
- **A small model is enough:** healing with Haiku 5.5 also succeeds 100% of the time, at about 1/36 of Opus's cost per heal.

Full numbers and method in [Benchmarks](#benchmarks).

## How it works

![Dual-track execution of one step](docs/images/dual-track.en.svg)

1. **Fast Path:** Playwright replays the saved selector (2 s timeout) and checks the step's **postcondition** (e.g. "the product is really in the cart"). On success the step is done, with no LLM call.
2. **Healing Path:** the accessibility tree is captured over the Chrome DevTools Protocol and pruned; every interactive element gets a `[ref_id]`. Claude answers with **Structured Outputs** whose JSON Schema restricts `ref_id` to elements that exist on the page, so it can never invent a selector. The postcondition is checked again after acting; a wrong pick is fed back to Claude with the reason.
3. **Auto-Patch:** a stable selector for the chosen element is generated **before** acting (`data-testid` > unique `id` > `aria-label` > semantic attributes > structural path) and written to SQLite on success, so the next run takes the Fast Path.

What Claude receives (sandbox V2: every id and class hashed, buttons wrapped in three extra `div`s):

```text
page "HealFlow Sandbox Shop"
  main
    search
      [7] textbox "Search products..." (value="")
      [8] button "Search"
      [9] combobox "Category" (value="All", options=All | Keyboards | Audio | Displays | Accessories)
    article
      heading "Wireless Mechanical Keyboard"
      text "Keyboards · $120"
      [11] button "Add to Cart"
```

## Architecture

![HealFlow architecture](docs/images/architecture.en.svg)

| Subsystem | Stack | Role |
|---|---|---|
| `backend/` | Python 3.12, FastAPI, Playwright (async), CDP, SQLAlchemy (async SQLite), Pydantic v2, Anthropic SDK | Dual-track executor, AXTree distiller, Claude healer, REST + WebSocket API |
| `frontend/` | Next.js 16 (App Router), TypeScript, Tailwind CSS 4, shadcn/ui | Live viewport with healing overlay, step timeline, telemetry, run history; zh-TW / English UI |
| `sandbox-site/` | Vite, React | Controlled e-commerce target; `?version=v1\|v2\|v3` switches between three redesigns |
| `backend/benchmarks/` | matplotlib | Three experiments, summary CSVs and charts |

## Quick start

### Docker (one command)

```bash
cp backend/.env.example backend/.env   # add ANTHROPIC_API_KEY (needed for self-healing only)
docker compose up --build
```

Open the dashboard at <http://localhost:3000>, pick a workflow and a site version, press Run. The API is on `:8000` and the sandbox on `:5180`.
Ports can be moved, e.g. `FRONTEND_PORT=3100 BACKEND_PORT=8001 docker compose up --build`.

### Local development

Requires Python 3.12 with [uv](https://docs.astral.sh/uv/), and Node.js 22 with pnpm.

```bash
make install        # dependencies for all three projects + Chromium
make dev-sandbox    # sandbox    http://localhost:5180
make dev-backend    # API        http://localhost:8000
make dev-frontend   # dashboard  http://localhost:3000
make test           # backend tests
make lint
```

### Configuration

`backend/.env` (template: [`backend/.env.example`](backend/.env.example)):

| Variable | Default | Meaning |
|---|---|---|
| `ANTHROPIC_API_KEY` | — | Needed by the Healing Path only |
| `HEALFLOW_HEALER_MODEL` | `claude-opus-5-5` | e.g. `claude-haiku-5-5` |
| `HEALFLOW_HEALER_EFFORT` | `low` | Picking one element from a list is a simple task |
| `HEALFLOW_FAST_PATH_TIMEOUT_MS` | `2000` | Fast Path timeout |
| `HEALFLOW_HEAL_MAX_ATTEMPTS` | `2` | Retries after a wrong pick |
| `HEALFLOW_HEAL_HIGHLIGHT_PAUSE_MS` | `0` | Holds the healing box on screen for demo recordings; keep 0 for benchmarks |

## Benchmarks

Every run uses a fresh browser context. A task counts as successful only if the sandbox's ground-truth state (`window.__sandbox`) ends up as intended (for example, the order's name, email and address are in the right fields), not merely because no action threw.

### Experiment 1: context compression

![Context size comparison](backend/benchmarks/results/charts/exp1_compression.en.png)

| Page | Raw HTML | Cleaned DOM | Distilled AXTree | Reduction |
|---|---:|---:|---:|---:|
| Sandbox (4 pages × 3 versions) | 1,303–3,784 | 212–1,343 | 128–526 | 81–92% |
| GitHub repository | 182,053 | 26,759 | 7,692 | 95.8% |
| Wikipedia article | 217,632 | 77,042 | 18,394 | 91.5% |
| Hacker News front page | 11,016 | 8,113 | 4,509 | 59.1% |

Tokens counted with tiktoken `o200k_base`; Claude's billed usage is taken from the API response. Cleaned DOM is a common HTML-cleaning baseline (script/style/svg removed, attributes cut to a semantic allow-list).

### Experiment 2: redesign survival and the Auto-Patch payoff

![Task success rate](backend/benchmarks/results/charts/exp2_success_rate.en.png)
![Wall time](backend/benchmarks/results/charts/exp2_latency.en.png)

### Experiment 3: cost and latency

LLM-only agent: Claude grounds every step on the AXTree; no selector is ever replayed.

![Cumulative cost and time](backend/benchmarks/results/charts/exp3_cumulative.en.png)

| Approach (all 10 tasks) | Cost | Wall time | Success |
|---|---:|---:|---:|
| LLM-only agent (Opus 5.5) | $0.31 | 122–128 s | 100% |
| LLM-only agent (Haiku 5.5) | $0.009 | 106–107 s | 100% |
| HealFlow, first run after a redesign (Opus 5.5) | $0.316 | 226–235 s | 100% |
| HealFlow, first run after a redesign (Haiku 5.5) | $0.009 | 210–212 s | 100% |
| HealFlow, after Auto-Patch | **$0** | **10.8 s** | 100% |

Raw data: [`exp1_compression.csv`](backend/benchmarks/results/summary/exp1_compression.csv), [`exp2_exp3_suites.csv`](backend/benchmarks/results/summary/exp2_exp3_suites.csv). To reproduce:

```bash
make bench-exp1          # free
make bench-exp2          # resumable, with a spending cap
make bench-exp2-haiku
make bench-exp3
make bench-charts        # regenerate summaries and charts (zh-TW and English)
```

### Limitations

- The sandbox and tasks were designed for this project and the redesigns are controlled, so the 100% success rates show that the mechanism works, not how robust it is on arbitrary real sites; validating on real sites is the next step.
- HealFlow's first healing run is slower than an LLM-only agent because each step first waits out the Fast Path timeout (2 s); that cost is paid once per redesign and shrinks with a shorter timeout.
- The sandbox home page's HTML is already lean, so its compression (~81%) is lower than on bloated real sites.
- Per-heal costs are estimated from public prices as of December 2026.

## Project layout

```text
healflow/
├── backend/
│   ├── app/
│   │   ├── api/          # REST, WebSocket, RunHub event bus
│   │   ├── engine/       # axtree.py · executor.py · healer.py · selector.py · browser.py
│   │   ├── models/       # SQLAlchemy tables, Pydantic schemas, events
│   │   └── services/     # run service (browser, streaming, write-back)
│   ├── benchmarks/       # 10 tasks, three experiments, charts
│   └── tests/            # pytest (incl. golden tests from real captures)
├── frontend/             # Next.js dashboard
├── sandbox-site/         # Vite sandbox (V1 / V2 / V3)
├── docs/images/          # README images
└── compose.yaml          # one-command docker compose
```

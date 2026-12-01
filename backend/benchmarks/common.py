"""Shared harness for the benchmark scripts.

- Every run gets a fresh browser context, so sandbox state never leaks.
- Results are appended to CSV row by row; a re-run skips rows already
  written, so an interrupted experiment resumes without paying twice.
- A spending cap stops an experiment before the next paid run once the
  estimated Claude cost reaches it.
"""

import csv
import time
from dataclasses import dataclass, field
from pathlib import Path

from app.core.config import Settings
from app.engine.browser import BrowserManager
from app.engine.executor import RunOutcome, StepOutcome, WorkflowExecutor
from app.engine.healer import Healer, estimate_cost
from app.models.schemas import Step
from app.services.runs import build_url
from benchmarks.tasks import Task

RESULTS = Path(__file__).parent / "results"
RAW = RESULTS / "raw"  # per-run logs: local only (gitignored)
SUMMARY = RESULTS / "summary"  # aggregated CSV: committed
CHARTS = RESULTS / "charts"  # PNG + SVG: committed

VERSIONS = ("v1", "v2", "v3")
OPUS = "claude-opus-5-5"
HAIKU = "claude-haiku-5-5"


class BudgetExceeded(RuntimeError):
    pass


@dataclass
class Budget:
    limit_usd: float
    spent_usd: float = 0.0

    def check(self) -> None:
        if self.spent_usd >= self.limit_usd:
            raise BudgetExceeded(f"spent ${self.spent_usd:.4f} of ${self.limit_usd:.2f}; stopping")

    def add(self, usd: float) -> None:
        self.spent_usd += usd


@dataclass
class CsvLog:
    """Append-only CSV; `has(key)` lets an interrupted run resume."""

    path: Path
    fields: list[str]
    key_fields: list[str]
    _keys: set[tuple[str, ...]] = field(default_factory=set)

    def __post_init__(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.exists():
            with self.path.open(newline="") as f:
                self._keys = {tuple(r[k] for k in self.key_fields) for r in csv.DictReader(f)}
        else:
            with self.path.open("w", newline="") as f:
                csv.DictWriter(f, self.fields).writeheader()

    def key(self, row: dict) -> tuple[str, ...]:
        return tuple(str(row[k]) for k in self.key_fields)

    def has(self, **key: object) -> bool:
        return tuple(str(key[k]) for k in self.key_fields) in self._keys

    def write(self, row: dict) -> None:
        with self.path.open("a", newline="") as f:
            csv.DictWriter(f, self.fields).writerow(row)
        self._keys.add(self.key(row))


RUN_FIELDS = [
    "experiment", "task_id", "version", "mode", "model", "repeat",
    "success", "duration_ms", "steps_total", "steps_done", "fast_steps", "healed_steps",
    "llm_calls", "llm_input_tokens", "llm_output_tokens", "cost_usd",
    "raw_html_tokens", "axtree_tokens", "failed_step", "error",
]  # fmt: skip
RUN_KEY = ["experiment", "task_id", "version", "mode", "model", "repeat"]

STEP_FIELDS = [
    "experiment", "task_id", "version", "mode", "model", "repeat", "step_id",
    "execution_mode", "status", "duration_ms", "llm_input_tokens", "llm_output_tokens",
    "old_selector", "new_selector", "reasoning", "error",
]  # fmt: skip


async def run_task(
    browser: BrowserManager,
    settings: Settings,
    task: Task,
    version: str,
    steps: list[Step] | None = None,
    *,
    healer: Healer | None,
    llm_only: bool = False,
) -> RunOutcome:
    """One run of one task in a fresh context. `steps` overrides the task's (e.g. patched selectors)."""
    async with browser.new_page() as page:
        executor = WorkflowExecutor(
            page,
            healer=healer,
            fast_path_timeout_ms=settings.fast_path_timeout_ms,
            expect_timeout_ms=settings.expect_timeout_ms,
            heal_max_attempts=settings.heal_max_attempts,
            llm_only=llm_only,
        )
        return await executor.run(
            build_url(settings.sandbox_url, task.target_url, version), steps or task.steps
        )


def patched_steps(steps: list[Step], outcome: RunOutcome) -> list[Step]:
    """Apply Auto-Patch exactly as the API does: healed steps take their new selector."""
    new = {
        o.step_id: o.new_selector
        for o in outcome.steps
        if o.mode == "HEALING_PATH" and o.status == "success" and o.new_selector
    }
    return [s.model_copy(update={"selector": new.get(s.step_id, s.selector)}) for s in steps]


def run_row(
    experiment: str, task: Task, version: str, mode: str, model: str, repeat: int, outcome: RunOutcome
) -> dict:
    steps: list[StepOutcome] = outcome.steps
    llm_in = sum(s.llm_input_tokens for s in steps)
    llm_out = sum(s.llm_output_tokens for s in steps)
    distilled = [s for s in steps if s.raw_html_tokens and s.axtree_tokens]
    failed = next((s for s in steps if s.status != "success"), None)
    return {
        "experiment": experiment,
        "task_id": task.task_id,
        "version": version,
        "mode": mode,
        "model": model,
        "repeat": repeat,
        "success": int(outcome.status == "completed"),
        "duration_ms": round(outcome.duration_ms, 1),
        "steps_total": len(task.steps),
        "steps_done": sum(1 for s in steps if s.status == "success"),
        "fast_steps": sum(1 for s in steps if s.mode == "FAST_PATH" and s.status == "success"),
        "healed_steps": sum(1 for s in steps if s.mode == "HEALING_PATH" and s.status == "success"),
        "llm_calls": sum(1 for s in steps if s.llm_output_tokens),
        "llm_input_tokens": llm_in,
        "llm_output_tokens": llm_out,
        "cost_usd": round(
            sum(estimate_cost(s.llm_model, s.llm_input_tokens, s.llm_output_tokens) for s in steps), 6
        ),
        "raw_html_tokens": sum(s.raw_html_tokens or 0 for s in distilled),
        "axtree_tokens": sum(s.axtree_tokens or 0 for s in distilled),
        "failed_step": failed.step_id if failed else "",
        "error": (failed.error or "")[:200] if failed else "",
    }


def step_rows(
    experiment: str, task: Task, version: str, mode: str, model: str, repeat: int, outcome: RunOutcome
) -> list[dict]:
    return [
        {
            "experiment": experiment,
            "task_id": task.task_id,
            "version": version,
            "mode": mode,
            "model": model,
            "repeat": repeat,
            "step_id": s.step_id,
            "execution_mode": s.mode,
            "status": s.status,
            "duration_ms": round(s.duration_ms, 1),
            "llm_input_tokens": s.llm_input_tokens,
            "llm_output_tokens": s.llm_output_tokens,
            "old_selector": s.old_selector,
            "new_selector": s.new_selector or "",
            "reasoning": (s.reasoning or "")[:300],
            "error": (s.error or "")[:200],
        }
        for s in outcome.steps
    ]


class Progress:
    def __init__(self, total: int) -> None:
        self.total, self.done, self.t0 = total, 0, time.perf_counter()

    def tick(self, label: str, budget: Budget) -> None:
        self.done += 1
        elapsed = time.perf_counter() - self.t0
        spent = f"spent ${budget.spent_usd:.4f}"
        print(f"[{self.done:>3}/{self.total}] {label:<44} {spent}  {elapsed / 60:5.1f} min", flush=True)

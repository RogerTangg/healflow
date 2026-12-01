"""Experiment 3 — cost and latency: pure LLM-driven vs HealFlow dual-track.

  llm_only   every step is grounded by the LLM on the distilled AXTree; no
             selector is ever replayed (the usual "browser agent" design).

HealFlow's own numbers for the comparison come from Experiment 2
(healflow_first = paying for a redesign once, healflow_patched = steady state).

Usage (from backend/):
  uv run --group bench python -m benchmarks.exp3_cost --models opus,haiku --repeats 5 --budget-usd 6
"""

import argparse
import asyncio

from app.core.config import Settings
from app.engine.browser import BrowserManager
from app.engine.healer import ClaudeHealer
from benchmarks.common import (
    HAIKU,
    OPUS,
    RAW,
    RUN_FIELDS,
    RUN_KEY,
    STEP_FIELDS,
    VERSIONS,
    Budget,
    BudgetExceeded,
    CsvLog,
    Progress,
    run_row,
    run_task,
    step_rows,
)
from benchmarks.tasks import TASKS

EXP = "exp3"
MODELS = {"opus": OPUS, "haiku": HAIKU}


async def main(args: argparse.Namespace) -> None:
    models = [MODELS[m] for m in args.models.split(",")]
    runs = CsvLog(RAW / "exp3_runs.csv", RUN_FIELDS, RUN_KEY)
    steps_log = CsvLog(RAW / "exp3_steps.csv", STEP_FIELDS, RUN_KEY + ["step_id"])
    tasks = [t for t in TASKS if not args.tasks or t.task_id in args.tasks.split(",")]
    budget = Budget(args.budget_usd)
    progress = Progress(args.repeats * len(tasks) * len(VERSIONS) * len(models))

    browser = BrowserManager(Settings())
    await browser.start()
    try:
        for repeat in range(1, args.repeats + 1):
            for model in models:
                settings = Settings(healer_model=model)
                healer = ClaudeHealer(settings)
                for task in tasks:
                    for version in VERSIONS:
                        key = dict(
                            experiment=EXP,
                            task_id=task.task_id,
                            version=version,
                            mode="llm_only",
                            model=model,
                            repeat=repeat,
                        )
                        if not runs.has(**key):
                            budget.check()
                            out = await run_task(
                                browser, settings, task, version, healer=healer, llm_only=True
                            )
                            row = run_row(EXP, task, version, "llm_only", model, repeat, out)
                            budget.add(row["cost_usd"])
                            runs.write(row)
                            for s in step_rows(EXP, task, version, "llm_only", model, repeat, out):
                                steps_log.write(s)
                        progress.tick(f"r{repeat} {task.task_id} {version} {model}", budget)
    except BudgetExceeded as exc:
        print(exc)
    finally:
        await browser.stop()
    print(f"done; this session spent ${budget.spent_usd:.4f}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--repeats", type=int, default=5)
    parser.add_argument("--budget-usd", type=float, required=True)
    parser.add_argument("--models", default="opus,haiku")
    parser.add_argument("--tasks", help="comma-separated task ids (default: all)")
    asyncio.run(main(parser.parse_args()))

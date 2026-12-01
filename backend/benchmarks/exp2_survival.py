"""Experiment 2 — redesign survival and the Auto-Patch payoff.

For each task, site version and repeat, three modes:

  playwright        V1 selectors, no healing (a conventional Playwright script)
  healflow_first    V1 selectors, healing on: the first encounter with the redesign
  healflow_patched  the selectors Auto-Patch wrote in healflow_first, healing on

Usage (from backend/):
  uv run --group bench python -m benchmarks.exp2_survival --repeats 5 --budget-usd 5
  uv run --group bench python -m benchmarks.exp2_survival --model haiku --repeats 5 --budget-usd 1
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
    patched_steps,
    run_row,
    run_task,
    step_rows,
)
from benchmarks.tasks import TASKS

EXP = "exp2"


async def main(args: argparse.Namespace) -> None:
    model = {"opus": OPUS, "haiku": HAIKU}[args.model]
    settings = Settings(healer_model=model)
    healer = ClaudeHealer(settings)
    runs = CsvLog(RAW / "exp2_runs.csv", RUN_FIELDS, RUN_KEY)
    steps_log = CsvLog(RAW / "exp2_steps.csv", STEP_FIELDS, RUN_KEY + ["step_id"])
    tasks = [t for t in TASKS if not args.tasks or t.task_id in args.tasks.split(",")]
    budget = Budget(args.budget_usd)
    progress = Progress(args.repeats * len(tasks) * len(VERSIONS))

    browser = BrowserManager(settings)
    await browser.start()
    try:
        # Repeat-major order: if the budget runs out, every task has the same number of repeats.
        for repeat in range(1, args.repeats + 1):
            for task in tasks:
                for version in VERSIONS:
                    label = f"r{repeat} {task.task_id} {version} {args.model}"

                    # The conventional script costs nothing; it is the same for every model,
                    # so it is recorded once (under the Opus run).
                    if model == OPUS and not runs.has(
                        experiment=EXP,
                        task_id=task.task_id,
                        version=version,
                        mode="playwright",
                        model="-",
                        repeat=repeat,
                    ):
                        out = await run_task(browser, settings, task, version, healer=None)
                        runs.write(run_row(EXP, task, version, "playwright", "-", repeat, out))

                    done = runs.has(
                        experiment=EXP,
                        task_id=task.task_id,
                        version=version,
                        mode="healflow_patched",
                        model=model,
                        repeat=repeat,
                    )
                    if not done:
                        budget.check()
                        first = await run_task(browser, settings, task, version, healer=healer)
                        second = await run_task(
                            browser, settings, task, version, patched_steps(task.steps, first), healer=healer
                        )
                        # Written together, so a crash in between re-runs the pair instead of orphaning one.
                        for mode, out in (("healflow_first", first), ("healflow_patched", second)):
                            row = run_row(EXP, task, version, mode, model, repeat, out)
                            budget.add(row["cost_usd"])
                            runs.write(row)
                            for s in step_rows(EXP, task, version, mode, model, repeat, out):
                                steps_log.write(s)
                    progress.tick(label, budget)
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
    parser.add_argument("--model", choices=["opus", "haiku"], default="opus")
    parser.add_argument("--tasks", help="comma-separated task ids, e.g. T1,T4 (default: all)")
    asyncio.run(main(parser.parse_args()))

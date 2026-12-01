"""Benchmark harness: resumable logs, the spending cap, Auto-Patch replay, task definitions."""

from pathlib import Path

import pytest

from app.engine.executor import RunOutcome, StepOutcome
from benchmarks.common import RUN_KEY, Budget, BudgetExceeded, CsvLog, patched_steps, run_row
from benchmarks.tasks import TASKS


def test_csv_log_resumes_from_existing_rows(tmp_path: Path) -> None:
    path = tmp_path / "runs.csv"
    log = CsvLog(path, RUN_KEY + ["success"], RUN_KEY)
    row = {
        "experiment": "exp2",
        "task_id": "T1",
        "version": "v2",
        "mode": "m",
        "model": "x",
        "repeat": 1,
        "success": 1,
    }
    log.write(row)

    reopened = CsvLog(path, RUN_KEY + ["success"], RUN_KEY)
    assert reopened.has(experiment="exp2", task_id="T1", version="v2", mode="m", model="x", repeat=1)
    assert not reopened.has(experiment="exp2", task_id="T1", version="v2", mode="m", model="x", repeat=2)


def test_budget_stops_before_the_next_paid_run() -> None:
    budget = Budget(0.05)
    budget.check()
    budget.add(0.06)
    with pytest.raises(BudgetExceeded):
        budget.check()


def test_patched_steps_take_only_successful_heals() -> None:
    steps = TASKS[0].steps[:2]
    outcome = RunOutcome(
        status="completed",
        duration_ms=1,
        steps=[
            StepOutcome(
                steps[0].step_id, "HEALING_PATH", "success", 1, steps[0].selector, new_selector="#new"
            ),
            StepOutcome(
                steps[1].step_id, "HEALING_PATH", "failed", 1, steps[1].selector, new_selector="#nope"
            ),
        ],
    )
    patched = patched_steps(steps, outcome)
    assert patched[0].selector == "#new"
    assert patched[1].selector == steps[1].selector
    assert steps[0].selector != "#new"  # originals untouched


def test_run_row_reports_failure_and_tokens() -> None:
    task = TASKS[0]
    outcome = RunOutcome(
        status="failed",
        duration_ms=1234.5,
        steps=[
            StepOutcome(
                "search",
                "HEALING_PATH",
                "success",
                900,
                "#a",
                llm_input_tokens=1000,
                llm_output_tokens=50,
                raw_html_tokens=3000,
                axtree_tokens=400,
                llm_model="claude-opus-5-5",
            ),
            StepOutcome("submit", "HEALING_PATH", "failed", 300, "#b", error="postcondition not met"),
        ],
    )
    row = run_row("exp2", task, "v2", "healflow_first", "claude-opus-5-5", 1, outcome)
    assert row["success"] == 0 and row["failed_step"] == "submit"
    assert row["steps_done"] == 1 and row["healed_steps"] == 1 and row["llm_calls"] == 1
    assert row["cost_usd"] == pytest.approx((1000 * 4 + 50 * 20) / 1e6)
    assert (row["raw_html_tokens"], row["axtree_tokens"]) == (3000, 400)


def test_every_task_ends_on_a_ground_truth_check() -> None:
    assert len(TASKS) == 10
    for task in TASKS:
        last = task.steps[-1].expect
        assert last is not None and (last.js or last.url_contains), task.task_id
        assert len({s.step_id for s in task.steps}) == len(task.steps), task.task_id

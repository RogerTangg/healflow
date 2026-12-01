"""Runs a workflow in the background: browser + screencast + executor + persistence."""

import asyncio
import time
from datetime import UTC, datetime
from urllib.parse import parse_qsl, urlencode, urljoin, urlsplit, urlunsplit

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.hub import RunChannel
from app.core.config import Settings
from app.engine.browser import BrowserManager, Screencaster
from app.engine.executor import StepOutcome, WorkflowExecutor
from app.engine.healer import Healer, estimate_cost
from app.models.db import Run, StepLog, Workflow
from app.models.events import RunFinished
from app.models.schemas import RunMetrics, RunRequest, Step, StepLogOut

# Strong references so background runs are not garbage-collected mid-flight.
_background: set[asyncio.Task[None]] = set()


def spawn(coro) -> None:
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


def build_url(base: str, path: str, version: str) -> str:
    """`http://host:5180` + `/cart` + `v2` -> `http://host:5180/cart?version=v2`."""
    parts = urlsplit(urljoin(base.rstrip("/") + "/", path.lstrip("/")))
    query = dict(parse_qsl(parts.query))
    query["version"] = version
    return urlunsplit(parts._replace(query=urlencode(query)))


async def _persist_step(
    factory: async_sessionmaker[AsyncSession], run_id: str, workflow_id: int, step: Step, out: StepOutcome
) -> None:
    async with factory() as db:
        db.add(
            StepLog(
                run_id=run_id,
                step_id=out.step_id,
                execution_mode=out.mode,
                status=out.status,
                duration_ms=out.duration_ms,
                raw_html_tokens=out.raw_html_tokens,
                axtree_tokens=out.axtree_tokens,
                llm_input_tokens=out.llm_input_tokens,
                llm_output_tokens=out.llm_output_tokens,
                llm_tokens=out.llm_tokens,
                old_selector=out.old_selector,
                new_selector=out.new_selector,
                llm_reasoning=out.reasoning,
                error=out.error,
            )
        )
        # Auto-Patch write-back: the next run of this workflow hits the Fast Path.
        if out.mode == "HEALING_PATH" and out.status == "success" and out.new_selector:
            workflow = await db.get(Workflow, workflow_id)
            if workflow is not None:
                healed_at = datetime.now(UTC).isoformat()
                workflow.steps_json = [
                    {**s, "selector": out.new_selector, "last_healed_at": healed_at}
                    if s["step_id"] == step.step_id
                    else s
                    for s in workflow.steps_json
                ]
        await db.commit()


async def execute_run(
    *,
    run_id: str,
    workflow_id: int,
    request: RunRequest,
    channel: RunChannel,
    browser: BrowserManager,
    factory: async_sessionmaker[AsyncSession],
    healer: Healer,
    settings: Settings,
) -> None:
    t0 = time.perf_counter()
    status, error, healed, tokens, model = "failed", None, 0, 0, None
    try:
        async with factory() as db:
            workflow = await db.get(Workflow, workflow_id)
            if workflow is None:
                raise LookupError(f"workflow {workflow_id} not found")
            steps = [Step.model_validate(s) for s in workflow.steps_json]
            url = build_url(settings.sandbox_url, workflow.target_url, request.target_version)

        async def on_step(step: Step, out: StepOutcome) -> None:
            await _persist_step(factory, run_id, workflow_id, step, out)

        async with (
            browser.new_page() as page,
            Screencaster(page, channel.publish, quality=settings.screencast_quality),
        ):
            executor = WorkflowExecutor(
                page,
                healer=healer if request.enable_healing else None,
                emit=channel.publish,
                on_step=on_step,
                fast_path_timeout_ms=settings.fast_path_timeout_ms,
                expect_timeout_ms=settings.expect_timeout_ms,
                heal_max_attempts=settings.heal_max_attempts,
                heal_highlight_pause_ms=settings.heal_highlight_pause_ms,
            )
            outcome = await executor.run(url, steps)
        status, healed, tokens = outcome.status, outcome.healed_count, outcome.total_tokens
        model = next((s.llm_model for s in outcome.steps if s.llm_model), None)
        failed = next((s for s in outcome.steps if s.status != "success"), None)
        error = f"step {failed.step_id}: {failed.error}" if failed else None
    except Exception as exc:  # browser / navigation failure: still close the run
        error = str(exc).splitlines()[0][:300] if str(exc) else type(exc).__name__

    duration = (time.perf_counter() - t0) * 1000
    async with factory() as db:
        run = await db.get(Run, run_id)
        if run is not None:
            run.status, run.error = status, error
            run.total_duration_ms, run.total_tokens, run.healed_count = duration, tokens, healed
            run.llm_model = model
            await db.commit()
    channel.publish(
        RunFinished(
            status="completed" if status == "completed" else "failed",
            total_duration_ms=duration,
            healed_count=healed,
            total_tokens=tokens,
            error=error,
        )
    )


async def run_metrics(db: AsyncSession, run: Run) -> RunMetrics:
    logs = (await db.scalars(select(StepLog).where(StepLog.run_id == run.id).order_by(StepLog.id))).all()
    fast = sum(1 for log in logs if log.execution_mode == "FAST_PATH" and log.status == "success")
    ratios = [
        1 - log.axtree_tokens / log.raw_html_tokens
        for log in logs
        if log.raw_html_tokens and log.axtree_tokens
    ]
    return RunMetrics(
        run_id=run.id,
        workflow_id=run.workflow_id,
        target_version=run.target_version,  # type: ignore[arg-type]
        enable_healing=run.enable_healing,
        status=run.status,
        total_duration_ms=run.total_duration_ms,
        total_tokens=run.total_tokens,
        healed_count=run.healed_count,
        llm_model=run.llm_model,
        error=run.error,
        created_at=run.created_at,
        fast_path_hit_rate=fast / len(logs) if logs else None,
        axtree_compression=sum(ratios) / len(ratios) if ratios else None,
        estimated_cost_usd=sum(
            estimate_cost(run.llm_model, log.llm_input_tokens, log.llm_output_tokens) for log in logs
        ),
        steps=[StepLogOut.model_validate(log) for log in logs],
    )

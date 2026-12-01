"""Scripted walkthrough of the sandbox used to demo live streaming (Phase 1).

Temporary: the dual-track executor (Phase 3) replaces this with real
workflows. The locators here are deliberately structural and
version-agnostic so the walkthrough runs on V1, V2 and V3 alike.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from playwright.async_api import Page

from app.models.events import RunEvent, RunFinished, StepCompleted, StepStarted


@dataclass(frozen=True)
class PreviewStep:
    step_id: str
    action: str
    description: str
    run: Callable[[Page], Awaitable[object]]


def build_steps(sandbox_url: str, version: str) -> list[PreviewStep]:
    return [
        PreviewStep(
            "step_1",
            "goto",
            f"Open sandbox ({version})",
            lambda p: p.goto(f"{sandbox_url}/?version={version}"),
        ),
        PreviewStep(
            "step_2",
            "fill",
            "Type 'keyboard' into search",
            lambda p: p.get_by_role("textbox").first.fill("keyboard"),
        ),
        PreviewStep(
            "step_3",
            "click",
            "Submit search",
            lambda p: p.locator("form[role=search] button[type=submit]").click(),
        ),
        PreviewStep(
            "step_4",
            "click",
            "Add first product to cart",
            lambda p: p.locator("article button").first.click(),
        ),
        PreviewStep("step_5", "click", "Open cart", lambda p: p.locator('header a[href^="/cart"]').click()),
    ]


async def run_preview(
    page: Page,
    sandbox_url: str,
    version: str,
    emit: Callable[[RunEvent], None],
    pause_s: float = 0.8,
) -> None:
    run_start = time.perf_counter()
    try:
        for step in build_steps(sandbox_url, version):
            emit(StepStarted(step_id=step.step_id, action=step.action, description=step.description))
            t0 = time.perf_counter()
            try:
                await step.run(page)
            except Exception as exc:
                ms = (time.perf_counter() - t0) * 1000
                emit(StepCompleted(step_id=step.step_id, status="failed", duration_ms=ms, error=str(exc)))
                raise
            ms = (time.perf_counter() - t0) * 1000
            emit(StepCompleted(step_id=step.step_id, status="success", duration_ms=ms))
            await asyncio.sleep(pause_s)  # slow down so a human can follow the stream
    except Exception as exc:
        total = (time.perf_counter() - run_start) * 1000
        emit(RunFinished(status="failed", total_duration_ms=total, error=str(exc)))
        return
    total = (time.perf_counter() - run_start) * 1000
    emit(RunFinished(status="completed", total_duration_ms=total))

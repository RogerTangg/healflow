"""Dual-track workflow executor: Fast Path -> Healing Path -> Auto-Patch.

For every step::

    Fast Path      page.locator(step.selector) + action, short timeout,
                   then the step's postcondition (`expect`).
       | locator timeout / strict-mode violation / postcondition failed
       v
    Healing Path   distill AXTree -> healer picks a ref_id -> act on it ->
                   check the postcondition. A wrong pick is fed back to the
                   healer as a failed attempt (bounded retries).
       | success
       v
    Auto-Patch     a stable selector for the healed element is generated
                   *before* acting (a click may navigate away) and reported
                   through `on_step`, so the next run hits the Fast Path.

The executor knows nothing about the database or HTTP: it reports through
the `emit` (live events) and `on_step` (persistence) callbacks.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from playwright.async_api import Error, Locator, Page

from app.engine.axtree import AXTreeSession, StaleRefError
from app.engine.browser import wait_for_dom_settle
from app.engine.healer import FailedAttempt, Healer, HealerError, HealRequest, estimate_cost
from app.engine.selector import generate_selector
from app.models.events import (
    BoundingBox,
    ExecutionMode,
    RunEvent,
    StepCompleted,
    StepHealed,
    StepHealing,
    StepHealTarget,
    StepStarted,
)
from app.models.schemas import Step

# Actions on a healed element get more time than the Fast Path: we already
# know the element exists, so a slow re-render should not fail the step.
_HEAL_ACTION_TIMEOUT_MS = 5000
_POLL_S = 0.1


class ExpectationFailed(AssertionError):
    """The action ran but the step's postcondition did not hold."""


@dataclass
class StepOutcome:
    step_id: str
    mode: ExecutionMode
    status: str  # success | failed
    duration_ms: float
    old_selector: str
    new_selector: str | None = None
    selector_strategy: str | None = None
    reasoning: str | None = None
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    raw_html_tokens: int | None = None
    axtree_tokens: int | None = None
    llm_model: str | None = None
    error: str | None = None

    @property
    def llm_tokens(self) -> int:
        return self.llm_input_tokens + self.llm_output_tokens


@dataclass
class RunOutcome:
    status: str  # completed | failed
    duration_ms: float
    steps: list[StepOutcome]

    @property
    def healed_count(self) -> int:
        return sum(1 for s in self.steps if s.mode == "HEALING_PATH" and s.status == "success")

    @property
    def total_tokens(self) -> int:
        return sum(s.llm_tokens for s in self.steps)


def _short(exc: BaseException) -> str:
    text = str(exc).strip()
    return text.splitlines()[0][:300] if text else type(exc).__name__


class WorkflowExecutor:
    def __init__(
        self,
        page: Page,
        *,
        healer: Healer | None,
        emit: Callable[[RunEvent], None] = lambda _e: None,
        on_step: Callable[[Step, StepOutcome], Awaitable[None]] | None = None,
        fast_path_timeout_ms: int = 2000,
        expect_timeout_ms: int = 3000,
        heal_max_attempts: int = 2,
        heal_highlight_pause_ms: int = 0,
        llm_only: bool = False,
    ) -> None:
        if llm_only and healer is None:
            raise ValueError("llm_only needs a healer")
        self.page = page
        self._healer = healer
        # Benchmark baseline: skip the Fast Path and ground every step with the LLM.
        self._llm_only = llm_only
        self._emit = emit
        self._on_step = on_step
        self._fast_timeout = fast_path_timeout_ms
        self._expect_timeout = expect_timeout_ms
        self._max_attempts = heal_max_attempts
        self._highlight_pause_s = heal_highlight_pause_ms / 1000
        self._ax: AXTreeSession | None = None

    async def run(self, url: str, steps: list[Step]) -> RunOutcome:
        t0 = time.perf_counter()
        outcomes: list[StepOutcome] = []
        try:
            await self.page.goto(url)
            await wait_for_dom_settle(self.page)
            for step in steps:
                outcome = await self.run_step(step)
                outcomes.append(outcome)
                if self._on_step:
                    await self._on_step(step, outcome)
                if outcome.status != "success":
                    break  # later steps depend on this one
        finally:
            if self._ax:
                await self._ax.close()
        status = (
            "completed"
            if len(outcomes) == len(steps) and all(o.status == "success" for o in outcomes)
            else "failed"
        )
        return RunOutcome(status=status, duration_ms=(time.perf_counter() - t0) * 1000, steps=outcomes)

    async def run_step(self, step: Step) -> StepOutcome:
        self._emit(
            StepStarted(
                step_id=step.step_id,
                action=step.action,
                description=step.semantic_intent,
                selector=step.selector,
            )
        )
        t0 = time.perf_counter()

        if self._llm_only:
            outcome = await self._heal(step, "LLM-only baseline: no selector is replayed", t0)
        else:
            # ① Fast Path: deterministic replay, zero LLM tokens.
            try:
                await self._perform(self.page.locator(step.selector), step, self._fast_timeout)
                await self._verify(step)
                outcome = StepOutcome(
                    step_id=step.step_id,
                    mode="FAST_PATH",
                    status="success",
                    duration_ms=(time.perf_counter() - t0) * 1000,
                    old_selector=step.selector,
                )
            except (Error, ExpectationFailed) as exc:
                if self._healer is None:
                    outcome = StepOutcome(
                        step_id=step.step_id,
                        mode="FAST_PATH",
                        status="failed",
                        duration_ms=(time.perf_counter() - t0) * 1000,
                        old_selector=step.selector,
                        error=_short(exc),
                    )
                else:
                    # ② Healing Path.
                    self._emit(StepHealing(step_id=step.step_id, reason=_short(exc)))
                    outcome = await self._heal(step, _short(exc), t0)

        self._emit(
            StepCompleted(
                step_id=step.step_id,
                status="success" if outcome.status == "success" else "failed",
                mode=outcome.mode,
                duration_ms=outcome.duration_ms,
                llm_tokens=outcome.llm_tokens,
                llm_input_tokens=outcome.llm_input_tokens,
                llm_output_tokens=outcome.llm_output_tokens,
                cost_usd=estimate_cost(
                    outcome.llm_model, outcome.llm_input_tokens, outcome.llm_output_tokens
                ),
                raw_html_tokens=outcome.raw_html_tokens,
                axtree_tokens=outcome.axtree_tokens,
                error=outcome.error,
            )
        )
        return outcome

    async def _heal(self, step: Step, failure: str, t0: float) -> StepOutcome:
        assert self._healer is not None
        if self._ax is None:
            self._ax = await AXTreeSession.create(self.page)
        outcome = StepOutcome(
            step_id=step.step_id,
            mode="HEALING_PATH",
            status="failed",
            duration_ms=0,
            old_selector=step.selector,
        )
        attempts: list[FailedAttempt] = []

        for attempt in range(1, self._max_attempts + 1):
            tree = await self._ax.distill()
            outcome.raw_html_tokens, outcome.axtree_tokens = tree.raw_html_tokens, tree.axtree_tokens
            try:
                decision = await self._healer.choose(
                    HealRequest(
                        step_id=step.step_id,
                        intent=step.semantic_intent,
                        action=step.action,
                        value=step.value,
                        failed_selector="(none)" if self._llm_only else step.selector,
                        failure=failure,
                        tree=tree,
                        previous_attempts=list(attempts),
                    )
                )
            except HealerError as exc:
                outcome.error = f"healer error: {exc}"
                break
            outcome.llm_input_tokens += decision.input_tokens
            outcome.llm_output_tokens += decision.output_tokens
            outcome.llm_model = decision.model or outcome.llm_model
            outcome.reasoning = decision.reasoning
            if decision.ref_id is None:
                outcome.error = "healer found no element matching the intent"
                break

            meta = tree.refs[decision.ref_id]
            target = f'{meta.role} "{meta.name}"'
            try:
                locator = await self._ax.locate(decision.ref_id)
                # ③ Auto-Patch selector + highlight box are captured BEFORE acting:
                # a click may navigate and detach the element.
                choice = await generate_selector(locator)
                box = await locator.bounding_box()
                # Tell the dashboard where the healer is about to act, while the element is on screen.
                self._emit(
                    StepHealTarget(
                        step_id=step.step_id,
                        ref_id=decision.ref_id,
                        target=target,
                        bbox=BoundingBox(**box) if box else None,
                    )
                )
                if self._highlight_pause_s:
                    await asyncio.sleep(self._highlight_pause_s)  # demo recordings only; 0 by default
                await self._perform(locator, step, _HEAL_ACTION_TIMEOUT_MS)
                await self._verify(step)
            except (Error, ExpectationFailed, StaleRefError) as exc:
                attempts.append(FailedAttempt(decision.ref_id, target, _short(exc)))
                outcome.error = f"attempt {attempt}: {target} -> {_short(exc)}"
                continue

            outcome.status = "success"
            outcome.error = None
            if choice:
                outcome.new_selector, outcome.selector_strategy = choice.selector, choice.strategy
            self._emit(
                StepHealed(
                    step_id=step.step_id,
                    ref_id=decision.ref_id,
                    target=target,
                    old_selector=step.selector,
                    new_selector=outcome.new_selector,
                    reasoning=decision.reasoning,
                    bbox=BoundingBox(**box) if box else None,
                    llm_tokens=outcome.llm_tokens,
                    attempts=attempt,
                )
            )
            break

        outcome.duration_ms = (time.perf_counter() - t0) * 1000
        return outcome

    async def _perform(self, locator: Locator, step: Step, timeout_ms: float) -> None:
        match step.action:
            case "click":
                await locator.click(timeout=timeout_ms)
            case "fill":
                await locator.fill(step.value or "", timeout=timeout_ms)
                # Built-in postcondition: the text actually landed in the field.
                if await locator.input_value(timeout=timeout_ms) != (step.value or ""):
                    raise ExpectationFailed("field value did not change")
            case "select":
                await locator.select_option(step.value, timeout=timeout_ms)
            case "press":
                await locator.press(step.value or "Enter", timeout=timeout_ms)
            case "wait":
                await locator.wait_for(state="visible", timeout=timeout_ms)

    async def _verify(self, step: Step) -> None:
        """Wait for the page to settle, then poll the postcondition until it holds."""
        await wait_for_dom_settle(self.page)
        expect = step.expect
        if expect is None or (expect.url_contains is None and expect.js is None):
            return
        deadline = time.perf_counter() + self._expect_timeout / 1000
        while True:
            try:
                ok = (expect.url_contains is None or expect.url_contains in self.page.url) and (
                    expect.js is None or bool(await self.page.evaluate(f"() => Boolean({expect.js})"))
                )
            except Error:
                ok = False  # context destroyed by a navigation: try again
            if ok:
                return
            if time.perf_counter() >= deadline:
                parts = [f"url contains {expect.url_contains!r}"] if expect.url_contains else []
                parts += [f"`{expect.js}`"] if expect.js else []
                raise ExpectationFailed(f"postcondition not met: {' and '.join(parts)}")
            await asyncio.sleep(_POLL_S)

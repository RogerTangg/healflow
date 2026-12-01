"""Dual-track executor against a tiny two-version shop, with a scripted healer."""

from collections.abc import AsyncIterator

import pytest
from playwright.async_api import Page

from app.engine.browser import BrowserManager
from app.engine.executor import StepOutcome, WorkflowExecutor
from app.engine.healer import HealDecision, HealRequest
from app.models.events import StepHealed, StepHealing, StepHealTarget
from app.models.schemas import Step

URL = "http://shop.test/"

ADD = "onclick=\"window.cart=(window.cart||[]).concat('{}')\""

V1 = """
<main>
  <input id="search" aria-label="Search products" />
  <article><h2>Keyboard</h2>
    <button id="add-kb" {kb}>Add to Cart</button></article>
  <article><h2>Mouse</h2>
    <button id="add-mouse" {mouse}>Add to Cart</button></article>
  <label>Size <select id="size"><option>S</option><option>L</option></select></label>
</main>
""".format(kb=ADD.format("kb"), mouse=ADD.format("mouse"))

# V2: every id hashed, buttons renamed and wrapped. V1 selectors all break.
V2 = """
<main>
  <div><div><input id="h-x1" aria-label="What are you looking for?" /></div></div>
  <article><h2>Keyboard</h2><div><div>
    <button id="h-x2" {kb}>Buy Now</button></div></div></article>
  <article><h2>Mouse</h2><div><div>
    <button id="h-x3" {mouse}>Buy Now</button></div></div></article>
  <label>Size <select id="h-x4"><option>S</option><option>L</option></select></label>
</main>
""".format(kb=ADD.format("kb"), mouse=ADD.format("mouse"))

STEPS = [
    Step(
        step_id="search", action="fill", value="mouse", selector="#search", semantic_intent="Type into search"
    ),
    Step.model_validate(
        {
            "step_id": "add",
            "action": "click",
            "selector": "#add-mouse",
            "semantic_intent": "Add the Mouse to the cart",
            "expect": {"js": "(window.cart || []).includes('mouse')"},
        }
    ),
    Step.model_validate(
        {
            "step_id": "size",
            "action": "select",
            "value": "L",
            "selector": "#size",
            "semantic_intent": "Pick size L",
            "expect": {"js": "document.querySelector('select').value === 'L'"},
        }
    ),
]


class ScriptedHealer:
    """Picks refs by (role, name, nth) per step; each pick in the list is one attempt."""

    def __init__(self, script: dict[str, list[tuple[str, str, int] | None]]) -> None:
        self.script = script
        self.requests: list[HealRequest] = []

    async def choose(self, request: HealRequest) -> HealDecision:
        self.requests.append(request)
        attempt = sum(1 for r in self.requests if r.step_id == request.step_id) - 1
        pick = self.script[request.step_id][attempt]
        if pick is None:
            return HealDecision(ref_id=None, reasoning="nothing fits", input_tokens=500, output_tokens=20)
        role, name, nth = pick
        refs = [r.ref_id for r in request.tree.refs.values() if r.role == role and r.name == name]
        return HealDecision(ref_id=refs[nth], reasoning=f"{name} #{nth}", input_tokens=500, output_tokens=20)


GOOD_SCRIPT: dict[str, list[tuple[str, str, int] | None]] = {
    "search": [("textbox", "What are you looking for?", 0)],
    "add": [("button", "Buy Now", 1)],
    "size": [("combobox", "Size", 0)],
}


@pytest.fixture
async def page(browser: BrowserManager) -> AsyncIterator[Page]:
    async with browser.new_page() as p:
        p.html = V1  # type: ignore[attr-defined]
        await p.route(URL + "**", lambda route: route.fulfill(body=p.html, content_type="text/html"))  # type: ignore[attr-defined]
        yield p


def executor(page: Page, healer: ScriptedHealer | None, events: list | None = None, **kw) -> WorkflowExecutor:
    sink = events if events is not None else []
    return WorkflowExecutor(page, healer=healer, emit=sink.append, fast_path_timeout_ms=500, **kw)


async def test_v1_runs_entirely_on_the_fast_path(page: Page) -> None:
    healer = ScriptedHealer(GOOD_SCRIPT)
    result = await executor(page, healer).run(URL, STEPS)

    assert result.status == "completed"
    assert [s.mode for s in result.steps] == ["FAST_PATH"] * 3
    assert result.total_tokens == 0 and healer.requests == []


async def test_v2_heals_every_step_and_auto_patches(page: Page) -> None:
    page.html = V2  # type: ignore[attr-defined]
    events: list = []
    patched: dict[str, StepOutcome] = {}

    async def on_step(step: Step, out: StepOutcome) -> None:
        patched[step.step_id] = out

    result = await executor(page, ScriptedHealer(GOOD_SCRIPT), events, on_step=on_step).run(URL, STEPS)

    assert result.status == "completed"
    assert [s.mode for s in result.steps] == ["HEALING_PATH"] * 3
    assert result.healed_count == 3
    assert [s.new_selector for s in result.steps] == ["#h-x1", "#h-x3", "#h-x4"]
    assert all(s.selector_strategy == "id" for s in result.steps)
    assert all(s.raw_html_tokens and s.axtree_tokens for s in result.steps)
    assert result.total_tokens == 3 * 520
    assert await page.evaluate("window.cart") == ["mouse"]  # the right card, not the first match
    assert set(patched) == {"search", "add", "size"}

    # The overlay box is announced before the action, then the heal is confirmed.
    kinds = [type(e).__name__ for e in events if isinstance(e, StepHealTarget | StepHealed)]
    assert kinds == ["StepHealTarget", "StepHealed"] * 3

    healed = [e for e in events if isinstance(e, StepHealed)]
    assert [e.old_selector for e in healed] == ["#search", "#add-mouse", "#size"]
    assert healed[1].target == 'button "Buy Now"' and healed[1].bbox is not None
    assert sum(isinstance(e, StepHealing) for e in events) == 3


async def test_patched_workflow_returns_to_the_fast_path(page: Page) -> None:
    page.html = V2  # type: ignore[attr-defined]
    first = await executor(page, ScriptedHealer(GOOD_SCRIPT)).run(URL, STEPS)
    patched = [
        s.model_copy(update={"selector": o.new_selector}) for s, o in zip(STEPS, first.steps, strict=True)
    ]

    healer = ScriptedHealer(GOOD_SCRIPT)
    second = await executor(page, healer).run(URL, patched)

    assert second.status == "completed"
    assert [s.mode for s in second.steps] == ["FAST_PATH"] * 3
    assert second.total_tokens == 0 and healer.requests == []


async def test_without_healing_a_broken_selector_fails_the_run(page: Page) -> None:
    page.html = V2  # type: ignore[attr-defined]
    result = await executor(page, None).run(URL, STEPS)

    assert result.status == "failed"
    assert len(result.steps) == 1  # later steps are skipped
    assert result.steps[0].status == "failed" and "Timeout" in (result.steps[0].error or "")


async def test_wrong_pick_is_caught_by_the_postcondition_and_retried(page: Page) -> None:
    page.html = V2  # type: ignore[attr-defined]
    script = GOOD_SCRIPT | {"add": [("button", "Buy Now", 0), ("button", "Buy Now", 1)]}  # keyboard first
    healer = ScriptedHealer(script)
    events: list = []

    result = await executor(page, healer, events).run(URL, STEPS[:2])

    add = result.steps[1]
    assert add.status == "success" and add.new_selector == "#h-x3"
    retry = [r for r in healer.requests if r.step_id == "add"][1]
    assert retry.previous_attempts[0].target == 'button "Buy Now"'
    assert "postcondition not met" in retry.previous_attempts[0].reason
    assert next(e for e in events if isinstance(e, StepHealed) and e.step_id == "add").attempts == 2


async def test_healer_finding_nothing_fails_the_step(page: Page) -> None:
    page.html = V2  # type: ignore[attr-defined]
    result = await executor(page, ScriptedHealer({"search": [None]})).run(URL, STEPS)

    assert result.status == "failed"
    assert result.steps[0].mode == "HEALING_PATH" and result.steps[0].status == "failed"
    assert result.steps[0].llm_tokens == 520  # the failed attempt still cost tokens
    assert result.steps[0].error == "healer found no element matching the intent"


async def test_llm_only_baseline_grounds_every_step_with_the_llm(page: Page) -> None:
    healer = ScriptedHealer(
        GOOD_SCRIPT | {"search": [("textbox", "Search products", 0)], "add": [("button", "Add to Cart", 1)]}
    )
    result = await executor(page, healer, llm_only=True).run(URL, STEPS)  # V1: selectors would work

    assert result.status == "completed"
    assert [s.mode for s in result.steps] == ["HEALING_PATH"] * 3
    assert len(healer.requests) == 3
    assert all(r.failed_selector == "(none)" for r in healer.requests)  # no selector hint


def test_llm_only_requires_a_healer(page: Page) -> None:
    with pytest.raises(ValueError):
        WorkflowExecutor(page, healer=None, llm_only=True)

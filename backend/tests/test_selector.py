"""Auto-Patch selector generation: priority order and uniqueness."""

from collections.abc import AsyncIterator

import pytest
from playwright.async_api import Page

from app.engine.browser import BrowserManager
from app.engine.selector import generate_selector

PAGE = """
<main id="shop">
  <button data-testid="buy-mouse" id="b1">Buy</button>
  <button id="checkout">Checkout</button>
  <button id="dup">One</button><span id="dup">Two</span>
  <button aria-label="Close dialog">x</button>
  <input name="email" placeholder="Email" />
  <input placeholder="Search" />
  <a href="/cart">Cart</a>
  <section><div><button>Plain</button></div><div><button>Plain</button></div></section>
  <button data-healflow-ref="7">Tagged</button>
</main>
"""


@pytest.fixture
async def page(browser: BrowserManager) -> AsyncIterator[Page]:
    async with browser.new_page() as p:
        await p.set_content(PAGE)
        yield p


@pytest.mark.parametrize(
    ("locator", "selector", "strategy"),
    [
        ("text=Buy", '[data-testid="buy-mouse"]', "data-testid"),  # testid beats id
        ("text=Checkout", "#checkout", "id"),
        ("button:has-text('x')", 'button[aria-label="Close dialog"]', "aria-label"),
        ("input[name=email]", 'input[name="email"]', "attributes"),
        ("input:not([name])", 'input[placeholder="Search"]', "attributes"),
        ("text=Cart", 'a[href="/cart"]', "attributes"),
    ],
)
async def test_priority_order(page: Page, locator: str, selector: str, strategy: str) -> None:
    choice = await generate_selector(page.locator(locator))
    assert choice is not None
    assert (choice.selector, choice.strategy) == (selector, strategy)
    assert await page.locator(choice.selector).count() == 1


async def test_duplicate_id_falls_through_to_structural_path(page: Page) -> None:
    choice = await generate_selector(page.locator("button#dup"))
    assert choice is not None and choice.strategy == "structural"
    assert choice.selector.startswith("#shop > ")  # anchored at the unique ancestor id
    assert await page.locator(choice.selector).evaluate("el => el.textContent") == "One"


async def test_structural_path_distinguishes_identical_buttons(page: Page) -> None:
    second = page.locator("section button").nth(1)
    choice = await generate_selector(second)
    assert choice is not None and choice.strategy == "structural"
    assert await page.locator(choice.selector).count() == 1
    assert await page.locator(choice.selector).evaluate(
        "(el) => el.parentElement === el.closest('section').children[1]"
    )


async def test_internal_ref_tag_is_never_used(page: Page) -> None:
    choice = await generate_selector(page.locator("text=Tagged"))
    assert choice is not None
    assert "healflow" not in choice.selector

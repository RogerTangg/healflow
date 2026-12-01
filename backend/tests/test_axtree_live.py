"""Live-browser tests: distill a real page, then act on elements by ref_id."""

from collections.abc import AsyncIterator

import pytest
from playwright.async_api import Page

from app.core.config import Settings
from app.engine.axtree import AXTreeSession, StaleRefError
from app.engine.browser import BrowserManager

PAGE = """
<main>
  <h1>Shop</h1>
  <div class="card"><div><div>
    <h2>Keyboard</h2><span>$120</span>
    <button onclick="window.clicked = 'keyboard'">Add to Cart</button>
  </div></div></div>
  <div class="card">
    <h2>Mouse</h2><span>$49</span>
    <button onclick="window.clicked = 'mouse'">Add to Cart</button>
  </div>
  <label>Email <input id="email" type="email" /></label>
  <label>Size
    <select id="size"><option>S</option><option>M</option><option>L</option></select>
  </label>
  <label><input id="agree" type="checkbox" /> I agree</label>
  <button style="display:none">Ghost</button>
  <div aria-hidden="true"><button>Decor</button></div>
  <button style="width:0;height:0;padding:0;border:0;overflow:hidden">Tiny</button>
  <div style="height:2000px"></div>
  <button id="far" onclick="window.clicked = 'far'">Far away</button>
</main>
"""


@pytest.fixture(scope="module")
async def browser() -> AsyncIterator[BrowserManager]:
    manager = BrowserManager(Settings(viewport_width=1000, viewport_height=700))
    await manager.start()
    yield manager
    await manager.stop()


@pytest.fixture
async def page(browser: BrowserManager) -> AsyncIterator[Page]:
    async with browser.new_page() as p:
        await p.set_content(PAGE)
        yield p


def ref_by(tree, role: str, name: str, nth: int = 0) -> int:
    matches = [r.ref_id for r in tree.refs.values() if r.role == role and r.name == name]
    return matches[nth]


async def test_distill_keeps_actionable_nodes_and_drops_noise(page: Page) -> None:
    session = await AXTreeSession.create(page)
    tree = await session.distill()

    assert "Ghost" not in tree.text  # display:none
    assert "Decor" not in tree.text  # aria-hidden
    assert "Tiny" not in tree.text  # zero-size
    assert 'textbox "Email" (value="")' in tree.text
    assert 'combobox "Size" (value="S", options=S | M | L)' in tree.text
    assert 'checkbox "I agree"' in tree.text
    assert tree.raw_html_tokens > tree.axtree_tokens > 0
    await session.close()


async def test_ref_id_actions_hit_the_exact_element(page: Page) -> None:
    session = await AXTreeSession.create(page)
    tree = await session.distill()

    # Two identical "Add to Cart" buttons: the ref must pick the second card.
    await (await session.locate(ref_by(tree, "button", "Add to Cart", nth=1))).click()
    assert await page.evaluate("window.clicked") == "mouse"

    await (await session.locate(ref_by(tree, "textbox", "Email"))).fill("a@b.co")
    await (await session.locate(ref_by(tree, "combobox", "Size"))).select_option("L")
    await (await session.locate(ref_by(tree, "checkbox", "I agree"))).check()
    state = await page.evaluate(
        "[document.querySelector('#email').value, document.querySelector('#size').value,"
        " document.querySelector('#agree').checked]"
    )
    assert state == ["a@b.co", "L", True]

    # Off-screen element: Playwright scrolls it into view before clicking.
    await (await session.locate(ref_by(tree, "button", "Far away"))).click()
    assert await page.evaluate("window.clicked") == "far"

    # Only one element is ever tagged.
    assert await page.locator("[data-healflow-ref]").count() == 1
    await session.close()


async def test_bbox_matches_rendered_position(page: Page) -> None:
    session = await AXTreeSession.create(page)
    tree = await session.distill()
    meta = tree.refs[ref_by(tree, "button", "Add to Cart", nth=1)]
    actual = await page.get_by_role("button", name="Add to Cart").nth(1).bounding_box()
    assert actual is not None and meta.bbox is not None
    assert abs(meta.bbox.x - actual["x"]) < 1 and abs(meta.bbox.y - actual["y"]) < 1
    await session.close()


async def test_stale_ref_raises(page: Page) -> None:
    session = await AXTreeSession.create(page)
    tree = await session.distill()
    ref = ref_by(tree, "button", "Far away")
    await page.evaluate("document.querySelector('#far').remove()")
    with pytest.raises(StaleRefError):
        await session.locate(ref)
    with pytest.raises(StaleRefError):
        await session.locate(9999)
    await session.close()


async def test_distill_waits_for_async_render(page: Page) -> None:
    """SPA updates land after the click resolves; distill must not see a stale page."""
    await page.evaluate(
        """() => {
          const b = document.createElement('button');
          b.textContent = 'Load more';
          b.onclick = () => setTimeout(() => {
            const n = document.createElement('button'); n.textContent = 'Late item';
            document.querySelector('main').prepend(n);
          }, 120);
          document.querySelector('main').prepend(b);
        }"""
    )
    session = await AXTreeSession.create(page)
    tree = await session.distill()
    await (await session.locate(ref_by(tree, "button", "Load more"))).click()
    tree = await session.distill()
    assert 'button "Late item"' in tree.text
    await session.close()

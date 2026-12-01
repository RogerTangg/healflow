"""Playwright browser lifecycle and CDP screencast streaming."""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from typing import Any

from playwright.async_api import Browser, CDPSession, Error, Page, Playwright, async_playwright

from app.core.config import Settings
from app.models.events import ScreencastFrame

# Resolves once the DOM has had no mutations for `quiet` ms (or after `limit` ms).
_SETTLE_JS = """([quiet, limit]) => new Promise((resolve) => {
  let timer;
  const done = () => { observer.disconnect(); clearTimeout(timer); clearTimeout(hard); resolve(); };
  const observer = new MutationObserver(() => { clearTimeout(timer); timer = setTimeout(done, quiet); });
  observer.observe(document, { subtree: true, childList: true, attributes: true, characterData: true });
  timer = setTimeout(done, quiet);
  const hard = setTimeout(done, limit);
})"""


async def wait_for_dom_settle(page: Page, quiet_ms: int = 150, limit_ms: int = 2000) -> None:
    """Wait until client-side rendering has finished reacting to the last action.

    SPA updates (React transitions, router navigations) land a few frames
    after a click resolves; snapshotting earlier would show a stale page.
    """
    for _ in range(2):  # retry once if a full navigation destroyed the context
        try:
            await page.evaluate(_SETTLE_JS, [quiet_ms, limit_ms])
            return
        except Error:
            await page.wait_for_load_state("domcontentloaded")


class BrowserManager:
    """One shared Chromium process; every run gets its own isolated context."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._pw: Playwright | None = None
        self._browser: Browser | None = None

    async def start(self) -> None:
        self._pw = await async_playwright().start()
        self._browser = await self._pw.chromium.launch(headless=self._settings.headless)

    async def stop(self) -> None:
        if self._browser:
            await self._browser.close()
        if self._pw:
            await self._pw.stop()

    @asynccontextmanager
    async def new_page(self) -> AsyncIterator[Page]:
        if self._browser is None:
            raise RuntimeError("BrowserManager.start() was not called")
        context = await self._browser.new_context(
            viewport={"width": self._settings.viewport_width, "height": self._settings.viewport_height}
        )
        try:
            yield await context.new_page()
        finally:
            await context.close()


class Screencaster:
    """Streams a page's pixels via CDP `Page.startScreencast`.

    Chrome only sends the next frame after the previous one was acknowledged
    with `Page.screencastFrameAck`, so we ack immediately on receipt; frame
    dropping for slow viewers happens downstream in the RunHub, not here.
    Chrome also only emits frames when the page repaints, so an idle page
    costs no bandwidth.
    """

    def __init__(self, page: Page, on_frame: Callable[[ScreencastFrame], None], quality: int = 60) -> None:
        self._page = page
        self._on_frame = on_frame
        self._quality = quality
        self._cdp: CDPSession | None = None

    async def start(self) -> None:
        viewport = self._page.viewport_size or {"width": 1280, "height": 800}
        self._cdp = await self._page.context.new_cdp_session(self._page)
        self._cdp.on("Page.screencastFrame", self._handle_frame)
        await self._cdp.send(
            "Page.startScreencast",
            {
                "format": "jpeg",
                "quality": self._quality,
                "maxWidth": viewport["width"],
                "maxHeight": viewport["height"],
            },
        )

    async def stop(self) -> None:
        if self._cdp is None:
            return
        try:
            await self._cdp.send("Page.stopScreencast")
            await self._cdp.detach()
        except Error:
            pass  # page / context already closed
        self._cdp = None

    async def _handle_frame(self, params: dict[str, Any]) -> None:
        cdp = self._cdp
        if cdp is None:
            return
        try:
            await cdp.send("Page.screencastFrameAck", {"sessionId": params["sessionId"]})
        except Error:
            return  # session closed between frame and ack
        meta = params["metadata"]
        self._on_frame(
            ScreencastFrame(
                data=params["data"],
                width=int(meta["deviceWidth"]),
                height=int(meta["deviceHeight"]),
            )
        )

    async def __aenter__(self) -> "Screencaster":
        await self.start()
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.stop()

import asyncio
import base64

from app.core.config import Settings
from app.engine.browser import BrowserManager, Screencaster
from app.models.events import ScreencastFrame


async def test_screencast_emits_jpeg_frames() -> None:
    browser = BrowserManager(Settings(viewport_width=800, viewport_height=600))
    await browser.start()
    frames: list[ScreencastFrame] = []
    got_frame = asyncio.Event()

    def on_frame(f: ScreencastFrame) -> None:
        frames.append(f)
        got_frame.set()

    try:
        async with browser.new_page() as page:
            await page.set_content("<button>Hello</button>")
            async with Screencaster(page, on_frame):
                # Trigger repaints: Chrome only emits frames when pixels change.
                await page.evaluate("document.body.style.background = 'red'")
                await asyncio.wait_for(got_frame.wait(), timeout=10)
    finally:
        await browser.stop()

    assert frames[0].width == 800
    assert base64.b64decode(frames[0].data)[:2] == b"\xff\xd8"  # JPEG magic bytes

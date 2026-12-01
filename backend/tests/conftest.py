from collections.abc import AsyncIterator

import pytest

from app.core.config import Settings
from app.engine.browser import BrowserManager


@pytest.fixture(scope="session")
async def browser() -> AsyncIterator[BrowserManager]:
    """One shared Chromium for all live-browser tests."""
    manager = BrowserManager(Settings(viewport_width=1000, viewport_height=700))
    await manager.start()
    yield manager
    await manager.stop()

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import runs
from app.api.hub import RunHub
from app.core.config import get_settings
from app.engine.browser import BrowserManager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    browser = BrowserManager(get_settings())
    await browser.start()
    app.state.browser = browser
    app.state.hub = RunHub()
    try:
        yield
    finally:
        await browser.stop()


app = FastAPI(title="HealFlow", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(runs.router)


@app.get("/api/health", tags=["meta"])
async def health() -> dict[str, str]:
    return {"status": "ok"}

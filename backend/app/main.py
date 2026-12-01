import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import runs, workflows
from app.api.hub import RunHub
from app.core.config import get_settings
from app.core.tokens import warm_up
from app.db import init_db, make_engine, make_session_factory
from app.engine.browser import BrowserManager
from app.engine.healer import ClaudeHealer
from app.seeds import seed_if_empty


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    engine = make_engine(settings.database_url)
    await init_db(engine)
    factory = make_session_factory(engine)
    async with factory() as db:
        await seed_if_empty(db)

    browser = BrowserManager(settings)
    await asyncio.gather(browser.start(), asyncio.to_thread(warm_up))
    app.state.browser = browser
    app.state.hub = RunHub()
    app.state.session_factory = factory
    app.state.healer = ClaudeHealer(settings)
    try:
        yield
    finally:
        await browser.stop()
        await engine.dispose()


app = FastAPI(title="HealFlow", version="0.3.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(workflows.router)
app.include_router(runs.router)


@app.get("/api/health", tags=["meta"])
async def health() -> dict[str, str]:
    return {"status": "ok"}

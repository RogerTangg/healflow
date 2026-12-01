import asyncio
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, TypeAdapter
from starlette.requests import HTTPConnection

from app.api.hub import RunHub
from app.core.config import Settings, get_settings
from app.engine.browser import BrowserManager, Screencaster
from app.engine.preview import run_preview
from app.models.events import RunEvent, RunFinished

router = APIRouter(tags=["runs"])

_event_json = TypeAdapter(RunEvent)
# Strong references so background runs are not garbage-collected mid-flight.
_background: set[asyncio.Task[None]] = set()


def get_hub(conn: HTTPConnection) -> RunHub:
    return conn.app.state.hub


def get_browser(conn: HTTPConnection) -> BrowserManager:
    return conn.app.state.browser


HubDep = Annotated[RunHub, Depends(get_hub)]
BrowserDep = Annotated[BrowserManager, Depends(get_browser)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


class PreviewRequest(BaseModel):
    version: Literal["v1", "v2", "v3"] = "v1"


class RunStarted(BaseModel):
    run_id: str


@router.post("/api/preview", status_code=status.HTTP_202_ACCEPTED)
async def start_preview(
    body: PreviewRequest, hub: HubDep, browser: BrowserDep, settings: SettingsDep
) -> RunStarted:
    """Start a scripted sandbox walkthrough and stream it on `/ws/runs/{run_id}`."""
    run_id = uuid.uuid4().hex[:12]
    channel = hub.create(run_id)

    async def job() -> None:
        try:
            async with (
                browser.new_page() as page,
                Screencaster(page, channel.publish, quality=settings.screencast_quality),
            ):
                await run_preview(page, settings.sandbox_url, body.version, channel.publish)
        except Exception as exc:  # browser-level failure: still tell viewers the run ended
            if not channel.finished:
                channel.publish(RunFinished(status="failed", total_duration_ms=0, error=str(exc)))

    task = asyncio.create_task(job())
    _background.add(task)
    task.add_done_callback(_background.discard)
    return RunStarted(run_id=run_id)


@router.websocket("/ws/runs/{run_id}")
async def run_events(websocket: WebSocket, run_id: str, hub: HubDep) -> None:
    channel = hub.get(run_id)
    if channel is None:
        await websocket.close(code=4404, reason="unknown run_id")
        return
    await websocket.accept()
    sub = channel.subscribe()
    try:
        async for event in sub:
            await websocket.send_text(_event_json.dump_json(event).decode())
        await websocket.close()
    except WebSocketDisconnect:
        pass
    finally:
        channel.unsubscribe(sub)

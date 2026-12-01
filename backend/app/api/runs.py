from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import TypeAdapter

from app.api.deps import DbDep, HubDep
from app.models.db import Run
from app.models.events import RunEvent
from app.models.schemas import RunMetrics
from app.services.runs import run_metrics

router = APIRouter(tags=["runs"])

_event_json = TypeAdapter(RunEvent)


@router.get("/api/runs/{run_id}/metrics")
async def get_run_metrics(run_id: str, db: DbDep) -> RunMetrics:
    run = await db.get(Run, run_id)
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return await run_metrics(db, run)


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

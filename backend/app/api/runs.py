from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import TypeAdapter
from sqlalchemy import select

from app.api.deps import DbDep, HubDep
from app.models.db import Run
from app.models.events import RunEvent
from app.models.schemas import RunMetrics, RunSummary, StepPath
from app.services.runs import run_metrics

router = APIRouter(tags=["runs"])

_event_json = TypeAdapter(RunEvent)


@router.get("/api/runs")
async def list_runs(
    db: DbDep,
    workflow_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 6,
) -> list[RunSummary]:
    """Most recent runs first, with each step's path for side-by-side comparison."""
    query = select(Run).order_by(Run.created_at.desc()).limit(limit)
    if workflow_id is not None:
        query = query.where(Run.workflow_id == workflow_id)
    summaries = []
    for run in (await db.scalars(query)).all():
        m = await run_metrics(db, run)
        summaries.append(
            RunSummary(
                run_id=m.run_id,
                workflow_id=m.workflow_id,
                target_version=m.target_version,
                enable_healing=m.enable_healing,
                status=m.status,
                created_at=m.created_at,
                total_duration_ms=m.total_duration_ms,
                total_tokens=m.total_tokens,
                healed_count=m.healed_count,
                estimated_cost_usd=m.estimated_cost_usd,
                steps=[StepPath.model_validate(s, from_attributes=True) for s in m.steps],
            )
        )
    return summaries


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

import uuid

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.api.deps import BrowserDep, DbDep, FactoryDep, HealerDep, HubDep, SettingsDep
from app.models.db import Run, Workflow
from app.models.schemas import RunRequest, RunStarted, Step, WorkflowCreate, WorkflowOut
from app.seeds import workflow_row
from app.services.runs import execute_run, spawn

router = APIRouter(prefix="/api/workflows", tags=["workflows"])


def _out(w: Workflow) -> WorkflowOut:
    return WorkflowOut(
        id=w.id,
        name=w.name,
        description=w.description,
        target_url=w.target_url,
        steps=[Step.model_validate(s) for s in w.steps_json],
        created_at=w.created_at,
        updated_at=w.updated_at,
    )


async def _get(db: DbDep, workflow_id: int) -> Workflow:
    workflow = await db.get(Workflow, workflow_id)
    if workflow is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "workflow not found")
    return workflow


@router.get("")
async def list_workflows(db: DbDep) -> list[WorkflowOut]:
    rows = (await db.scalars(select(Workflow).order_by(Workflow.id))).all()
    return [_out(w) for w in rows]


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workflow(body: WorkflowCreate, db: DbDep) -> WorkflowOut:
    workflow = workflow_row(body)
    db.add(workflow)
    await db.commit()
    return _out(workflow)


@router.get("/{workflow_id}")
async def get_workflow(workflow_id: int, db: DbDep) -> WorkflowOut:
    return _out(await _get(db, workflow_id))


@router.post("/{workflow_id}/reset")
async def reset_workflow(workflow_id: int, db: DbDep) -> WorkflowOut:
    """Restore the originally authored selectors (undo every Auto-Patch)."""
    workflow = await _get(db, workflow_id)
    workflow.steps_json = [dict(s) for s in workflow.baseline_steps_json]
    await db.commit()
    return _out(workflow)


@router.post("/{workflow_id}/run", status_code=status.HTTP_202_ACCEPTED)
async def run_workflow(
    workflow_id: int,
    body: RunRequest,
    db: DbDep,
    hub: HubDep,
    browser: BrowserDep,
    healer: HealerDep,
    factory: FactoryDep,
    settings: SettingsDep,
) -> RunStarted:
    """Start an async run; stream it on `WS /ws/runs/{run_id}`."""
    await _get(db, workflow_id)
    run_id = uuid.uuid4().hex[:12]
    db.add(
        Run(
            id=run_id,
            workflow_id=workflow_id,
            target_version=body.target_version,
            enable_healing=body.enable_healing,
        )
    )
    await db.commit()
    channel = hub.create(run_id)
    spawn(
        execute_run(
            run_id=run_id,
            workflow_id=workflow_id,
            request=body,
            channel=channel,
            browser=browser,
            factory=factory,
            healer=healer,
            settings=settings,
        )
    )
    return RunStarted(run_id=run_id)

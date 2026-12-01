"""Pydantic schemas for workflows, steps and run metrics."""

from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field


def _as_utc(value: datetime) -> datetime:
    # SQLite drops the timezone; every timestamp we store is UTC.
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value


# Serialized with an explicit offset, so browsers don't read UTC as local time.
UtcDatetime = Annotated[datetime, AfterValidator(_as_utc)]

Action = Literal["click", "fill", "select", "press", "wait"]
SiteVersion = Literal["v1", "v2", "v3"]
ExecutionMode = Literal["FAST_PATH", "HEALING_PATH"]


class Expect(BaseModel):
    """Postcondition checked after a step; a step only succeeds if it holds.

    Without it, a healed action that hit the wrong element would still count
    as "success". `js` is a JavaScript expression evaluated in the page.
    """

    url_contains: str | None = None
    js: str | None = None


class Step(BaseModel):
    step_id: str
    action: Action
    value: str | None = None
    selector: str = Field(description="CSS selector used by the Fast Path")
    semantic_intent: str = Field(description="What the step is for; used by the Healing Path")
    expect: Expect | None = None
    last_healed_at: UtcDatetime | None = None


class WorkflowCreate(BaseModel):
    name: str
    description: str = ""
    target_url: str = "/"
    steps: Annotated[list[Step], Field(min_length=1)]


class WorkflowOut(WorkflowCreate):
    id: int
    created_at: UtcDatetime
    updated_at: UtcDatetime


class RunRequest(BaseModel):
    target_version: SiteVersion = "v1"
    enable_healing: bool = True


class RunStarted(BaseModel):
    run_id: str


class StepLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    step_id: str
    execution_mode: ExecutionMode
    status: Literal["success", "failed"]
    duration_ms: float
    raw_html_tokens: int | None
    axtree_tokens: int | None
    llm_input_tokens: int
    llm_output_tokens: int
    llm_tokens: int
    old_selector: str | None
    new_selector: str | None
    llm_reasoning: str | None
    error: str | None


class RunMetrics(BaseModel):
    run_id: str
    workflow_id: int
    target_version: SiteVersion
    enable_healing: bool
    status: str
    total_duration_ms: float | None
    total_tokens: int
    healed_count: int
    llm_model: str | None
    error: str | None
    created_at: UtcDatetime
    fast_path_hit_rate: float | None = Field(description="Share of executed steps that ran on the Fast Path")
    axtree_compression: float | None = Field(description="Mean token reduction of distillations in this run")
    estimated_cost_usd: float
    steps: list[StepLogOut]


class StepPath(BaseModel):
    """One step of a past run, as drawn in the run history's path strip."""

    step_id: str
    execution_mode: ExecutionMode
    status: Literal["success", "failed"]
    duration_ms: float


class RunSummary(BaseModel):
    run_id: str
    workflow_id: int
    target_version: SiteVersion
    enable_healing: bool
    status: str
    created_at: UtcDatetime
    total_duration_ms: float | None
    total_tokens: int
    healed_count: int
    estimated_cost_usd: float
    steps: list[StepPath]

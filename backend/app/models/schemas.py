"""Pydantic schemas for workflows, steps and run metrics."""

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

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
    last_healed_at: datetime | None = None


class WorkflowCreate(BaseModel):
    name: str
    description: str = ""
    target_url: str = "/"
    steps: Annotated[list[Step], Field(min_length=1)]


class WorkflowOut(WorkflowCreate):
    id: int
    created_at: datetime
    updated_at: datetime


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
    created_at: datetime
    fast_path_hit_rate: float | None = Field(description="Share of executed steps that ran on the Fast Path")
    axtree_compression: float | None = Field(description="Mean token reduction of distillations in this run")
    estimated_cost_usd: float
    steps: list[StepLogOut]

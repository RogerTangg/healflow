"""Events pushed to the dashboard over `WS /ws/runs/{run_id}`.

Every event is a JSON object with a `type` discriminator, so the frontend can
switch on it with full type safety.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, Field

ExecutionMode = Literal["FAST_PATH", "HEALING_PATH"]


class BoundingBox(BaseModel):
    """Viewport coordinates in CSS px."""

    x: float
    y: float
    width: float
    height: float


class ScreencastFrame(BaseModel):
    type: Literal["screencast_frame"] = "screencast_frame"
    data: str = Field(description="Base64-encoded JPEG frame from CDP Page.screencastFrame")
    width: int
    height: int


class StepStarted(BaseModel):
    type: Literal["step_started"] = "step_started"
    step_id: str
    action: str
    description: str
    selector: str


class StepHealing(BaseModel):
    """The Fast Path failed and the Healing Path took over."""

    type: Literal["step_healing"] = "step_healing"
    step_id: str
    reason: str


class StepHealTarget(BaseModel):
    """The healer chose an element and is about to act on it (box for the live overlay)."""

    type: Literal["step_heal_target"] = "step_heal_target"
    step_id: str
    ref_id: int
    target: str
    bbox: BoundingBox | None


class StepHealed(BaseModel):
    type: Literal["step_healed"] = "step_healed"
    step_id: str
    ref_id: int
    target: str = Field(description='Role and name of the chosen element, e.g. button "Buy Now"')
    old_selector: str
    new_selector: str | None
    reasoning: str
    bbox: BoundingBox | None
    llm_tokens: int
    attempts: int


class StepCompleted(BaseModel):
    type: Literal["step_completed"] = "step_completed"
    step_id: str
    status: Literal["success", "failed"]
    mode: ExecutionMode = "FAST_PATH"
    duration_ms: float
    llm_tokens: int = 0
    llm_input_tokens: int = 0
    llm_output_tokens: int = 0
    cost_usd: float = 0.0
    raw_html_tokens: int | None = None
    axtree_tokens: int | None = None
    error: str | None = None


class RunFinished(BaseModel):
    type: Literal["run_finished"] = "run_finished"
    status: Literal["completed", "failed"]
    total_duration_ms: float
    healed_count: int = 0
    total_tokens: int = 0
    error: str | None = None


RunEvent = Annotated[
    ScreencastFrame | StepStarted | StepHealing | StepHealTarget | StepHealed | StepCompleted | RunFinished,
    Field(discriminator="type"),
]

/** Mirrors backend `app/models/events.py` (discriminated on `type`). */

export type ExecutionMode = "FAST_PATH" | "HEALING_PATH";
export type SiteVersion = "v1" | "v2" | "v3";

export interface BoundingBox {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface ScreencastFrame {
  type: "screencast_frame";
  data: string; // base64 JPEG
  width: number;
  height: number;
}

export interface StepStarted {
  type: "step_started";
  step_id: string;
  action: string;
  description: string;
  selector: string;
}

export interface StepHealing {
  type: "step_healing";
  step_id: string;
  reason: string;
}

export interface StepHealTarget {
  type: "step_heal_target";
  step_id: string;
  ref_id: number;
  target: string;
  bbox: BoundingBox | null;
}

export interface StepHealed {
  type: "step_healed";
  step_id: string;
  ref_id: number;
  target: string;
  old_selector: string;
  new_selector: string | null;
  reasoning: string;
  bbox: BoundingBox | null;
  llm_tokens: number;
  attempts: number;
}

export interface StepCompleted {
  type: "step_completed";
  step_id: string;
  status: "success" | "failed";
  mode: ExecutionMode;
  duration_ms: number;
  llm_tokens: number;
  llm_input_tokens: number;
  llm_output_tokens: number;
  cost_usd: number;
  raw_html_tokens: number | null;
  axtree_tokens: number | null;
  error: string | null;
}

export interface RunFinished {
  type: "run_finished";
  status: "completed" | "failed";
  total_duration_ms: number;
  healed_count: number;
  total_tokens: number;
  error: string | null;
}

export type RunEvent =
  | ScreencastFrame
  | StepStarted
  | StepHealing
  | StepHealTarget
  | StepHealed
  | StepCompleted
  | RunFinished;

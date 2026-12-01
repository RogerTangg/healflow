/** Mirrors backend `app/models/events.py` (discriminated on `type`). */

export type ExecutionMode = "FAST_PATH" | "HEALING_PATH";
export type SiteVersion = "v1" | "v2" | "v3";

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
}

export interface StepCompleted {
  type: "step_completed";
  step_id: string;
  status: "success" | "failed";
  mode: ExecutionMode;
  duration_ms: number;
  error: string | null;
}

export interface RunFinished {
  type: "run_finished";
  status: "completed" | "failed";
  total_duration_ms: number;
  error: string | null;
}

export type RunEvent = ScreencastFrame | StepStarted | StepCompleted | RunFinished;

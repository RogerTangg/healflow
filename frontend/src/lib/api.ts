import type { ExecutionMode, SiteVersion } from "./events";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const WS_URL = API_URL.replace(/^http/, "ws");
export const SANDBOX_URL = process.env.NEXT_PUBLIC_SANDBOX_URL ?? "http://localhost:5180";

export interface WorkflowStep {
  step_id: string;
  action: string;
  value: string | null;
  selector: string;
  semantic_intent: string;
  last_healed_at: string | null;
}

export interface Workflow {
  id: number;
  name: string;
  description: string;
  target_url: string;
  steps: WorkflowStep[];
}

export interface RunSummary {
  run_id: string;
  workflow_id: number;
  target_version: SiteVersion;
  enable_healing: boolean;
  status: "running" | "completed" | "failed";
  created_at: string;
  total_duration_ms: number | null;
  total_tokens: number;
  healed_count: number;
  estimated_cost_usd: number;
  steps: { step_id: string; execution_mode: ExecutionMode; status: "success" | "failed"; duration_ms: number }[];
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) throw new Error(`${init?.method ?? "GET"} ${path} → ${res.status}`);
  return (await res.json()) as T;
}

export const listWorkflows = () => request<Workflow[]>("/api/workflows");

export const resetWorkflow = (id: number) => request<Workflow>(`/api/workflows/${id}/reset`, { method: "POST" });

export const listRuns = (workflowId: number, limit = 6) =>
  request<RunSummary[]>(`/api/runs?workflow_id=${workflowId}&limit=${limit}`);

export async function runWorkflow(id: number, targetVersion: SiteVersion, enableHealing: boolean): Promise<string> {
  const { run_id } = await request<{ run_id: string }>(`/api/workflows/${id}/run`, {
    method: "POST",
    body: JSON.stringify({ target_version: targetVersion, enable_healing: enableHealing }),
  });
  return run_id;
}

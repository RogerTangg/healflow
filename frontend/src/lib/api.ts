import type { SiteVersion } from "./events";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const WS_URL = API_URL.replace(/^http/, "ws");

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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
  });
  if (!res.ok) throw new Error(`${init?.method ?? "GET"} ${path} failed: ${res.status}`);
  return (await res.json()) as T;
}

export const listWorkflows = () => request<Workflow[]>("/api/workflows");

export const resetWorkflow = (id: number) => request<Workflow>(`/api/workflows/${id}/reset`, { method: "POST" });

export async function runWorkflow(id: number, targetVersion: SiteVersion, enableHealing: boolean): Promise<string> {
  const { run_id } = await request<{ run_id: string }>(`/api/workflows/${id}/run`, {
    method: "POST",
    body: JSON.stringify({ target_version: targetVersion, enable_healing: enableHealing }),
  });
  return run_id;
}

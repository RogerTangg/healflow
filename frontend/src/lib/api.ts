import type { SiteVersion } from "./events";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const WS_URL = API_URL.replace(/^http/, "ws");

export async function startPreview(version: SiteVersion): Promise<string> {
  const res = await fetch(`${API_URL}/api/preview`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ version }),
  });
  if (!res.ok) throw new Error(`POST /api/preview failed: ${res.status}`);
  const { run_id } = (await res.json()) as { run_id: string };
  return run_id;
}

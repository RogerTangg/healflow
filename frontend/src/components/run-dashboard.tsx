"use client";

import { useEffect, useState } from "react";
import { Play, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { LiveViewport } from "@/components/live-viewport";
import { RunPanel } from "@/components/run-panel";
import { listWorkflows, resetWorkflow, runWorkflow, type Workflow } from "@/lib/api";
import type { SiteVersion } from "@/lib/events";

const VERSIONS: { key: SiteVersion; label: string }[] = [
  { key: "v1", label: "V1 Baseline" },
  { key: "v2", label: "V2 Refactor" },
  { key: "v3", label: "V3 Redesign" },
];

export function RunDashboard() {
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [workflowId, setWorkflowId] = useState<number | null>(null);
  const [version, setVersion] = useState<SiteVersion>("v1");
  const [healing, setHealing] = useState(true);
  const [runId, setRunId] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    listWorkflows()
      .then((list) => {
        setWorkflows(list);
        setWorkflowId((id) => id ?? list[0]?.id ?? null);
      })
      .catch((e: unknown) => setError(e instanceof Error ? e.message : String(e)));
  }, [runId]); // refetch after each run start so patched selectors show up

  const selected = workflows.find((w) => w.id === workflowId);

  const act = async (fn: () => Promise<void>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const onRun = () =>
    act(async () => {
      if (workflowId !== null) setRunId(await runWorkflow(workflowId, version, healing));
    });

  const onReset = () =>
    act(async () => {
      if (workflowId === null) return;
      const updated = await resetWorkflow(workflowId);
      setWorkflows((ws) => ws.map((w) => (w.id === updated.id ? updated : w)));
    });

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
        <div role="group" aria-label="Workflow" className="flex gap-1 rounded-lg border p-1">
          {workflows.map((w) => (
            <Button
              key={w.id}
              size="sm"
              variant={w.id === workflowId ? "default" : "ghost"}
              aria-pressed={w.id === workflowId}
              onClick={() => setWorkflowId(w.id)}
            >
              {w.name}
            </Button>
          ))}
        </div>
        <div role="group" aria-label="Target site version" className="flex gap-1 rounded-lg border p-1">
          {VERSIONS.map((v) => (
            <Button
              key={v.key}
              size="sm"
              variant={v.key === version ? "default" : "ghost"}
              aria-pressed={v.key === version}
              onClick={() => setVersion(v.key)}
            >
              {v.label}
            </Button>
          ))}
        </div>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={healing} onChange={(e) => setHealing(e.target.checked)} />
          Self-healing
        </label>
        <Button onClick={onRun} disabled={busy || workflowId === null}>
          <Play className="size-4" aria-hidden />
          Run
        </Button>
        <Button variant="outline" onClick={onReset} disabled={busy || workflowId === null}>
          <RotateCcw className="size-4" aria-hidden />
          Reset selectors
        </Button>
        {error && <p className="text-sm text-red-600">{error}</p>}
      </div>

      {selected && (
        <p className="font-mono text-xs text-muted-foreground">
          {selected.steps.map((s) => s.selector).join("  ·  ")}
        </p>
      )}

      {runId ? (
        <RunPanel key={runId} runId={runId} />
      ) : (
        <Card>
          <CardContent>
            <LiveViewport />
          </CardContent>
        </Card>
      )}
    </div>
  );
}

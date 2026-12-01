"use client";

import { CheckCircle2, Loader2, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LiveViewport } from "@/components/live-viewport";
import { useRunStream, type StepState } from "@/lib/use-run-stream";

function StepIcon({ step }: { step: StepState }) {
  if (!step.result) return <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="running" />;
  return step.result.status === "success" ? (
    <CheckCircle2 className="size-4 text-emerald-600" aria-label="success" />
  ) : (
    <XCircle className="size-4 text-red-600" aria-label="failed" />
  );
}

/** One run: live viewport + step list. Mount with `key={runId}`. */
export function RunPanel({ runId }: { runId: string }) {
  const { status, steps, finished, subscribeFrames } = useRunStream(runId);

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_340px]">
      <Card>
        <CardHeader className="flex flex-row items-center justify-between">
          <CardTitle>Live Viewport</CardTitle>
          <Badge variant={status === "live" ? "default" : "secondary"}>{status}</Badge>
        </CardHeader>
        <CardContent>
          <LiveViewport subscribeFrames={subscribeFrames} />
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Steps</CardTitle>
          <p className="font-mono text-xs text-muted-foreground">run {runId}</p>
        </CardHeader>
        <CardContent className="space-y-3">
          {steps.length === 0 && <p className="text-sm text-muted-foreground">Waiting for steps…</p>}
          <ol className="space-y-2">
            {steps.map((s) => (
              <li key={s.step_id} className="flex items-start gap-2 text-sm">
                <span className="mt-0.5">
                  <StepIcon step={s} />
                </span>
                <span className="flex-1">
                  {s.description}
                  {s.result?.error && <span className="block text-xs text-red-600">{s.result.error}</span>}
                </span>
                {s.result && (
                  <span className="font-mono text-xs tabular-nums text-muted-foreground">
                    {Math.round(s.result.duration_ms)} ms
                  </span>
                )}
              </li>
            ))}
          </ol>
          {finished && (
            <p className="border-t pt-3 text-sm">
              Run {finished.status} in{" "}
              <span className="font-mono tabular-nums">{(finished.total_duration_ms / 1000).toFixed(1)} s</span>
            </p>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

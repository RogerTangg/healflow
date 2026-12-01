"use client";

import { CheckCircle2, Loader2, Wrench, XCircle } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { LiveViewport } from "@/components/live-viewport";
import { useRunStream, type StepState } from "@/lib/use-run-stream";

function StepIcon({ step }: { step: StepState }) {
  if (!step.result) {
    return step.healing ? (
      <Wrench className="size-4 animate-pulse text-amber-600" aria-label="healing" />
    ) : (
      <Loader2 className="size-4 animate-spin text-muted-foreground" aria-label="running" />
    );
  }
  if (step.result.status === "failed") return <XCircle className="size-4 text-red-600" aria-label="failed" />;
  return step.result.mode === "HEALING_PATH" ? (
    <CheckCircle2 className="size-4 text-amber-600" aria-label="self-healed" />
  ) : (
    <CheckCircle2 className="size-4 text-emerald-600" aria-label="fast path" />
  );
}

function ModeLabel({ step }: { step: StepState }) {
  if (!step.result) return step.healing ? <span className="text-amber-700">healing…</span> : null;
  if (step.result.status === "failed") return <span className="text-red-600">failed</span>;
  return step.result.mode === "HEALING_PATH" ? (
    <span className="text-amber-700">healed</span>
  ) : (
    <span className="text-emerald-700">fast path</span>
  );
}

/** One run: live viewport + step timeline. Mount with `key={runId}`. */
export function RunPanel({ runId }: { runId: string }) {
  const { status, steps, finished, subscribeFrames } = useRunStream(runId);

  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_380px]">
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
          <ol className="space-y-3">
            {steps.map((s) => (
              <li key={s.step_id} className="text-sm">
                <div className="flex items-start gap-2">
                  <span className="mt-0.5">
                    <StepIcon step={s} />
                  </span>
                  <span className="flex-1">{s.description}</span>
                  <span className="font-mono text-xs tabular-nums text-muted-foreground">
                    {s.result && `${Math.round(s.result.duration_ms)} ms`}
                  </span>
                </div>
                <div className="ml-6 space-y-1 text-xs">
                  <ModeLabel step={s} />
                  {s.healed && (
                    <div className="space-y-1 rounded-md border border-amber-200 bg-amber-50 p-2 text-amber-950">
                      <p className="font-mono">
                        <span className="line-through opacity-60">{s.healed.old_selector}</span>
                        {" → "}
                        <span>{s.healed.new_selector ?? "(no stable selector)"}</span>
                      </p>
                      <p>
                        {s.healed.target} · {s.healed.llm_tokens} tokens
                        {s.healed.attempts > 1 && ` · ${s.healed.attempts} attempts`}
                      </p>
                      <p className="italic">{s.healed.reasoning}</p>
                    </div>
                  )}
                  {s.result?.error && <p className="text-red-600">{s.result.error}</p>}
                </div>
              </li>
            ))}
          </ol>
          {finished && (
            <div className="space-y-1 border-t pt-3 text-sm">
              <p>
                Run {finished.status} in{" "}
                <span className="font-mono tabular-nums">{(finished.total_duration_ms / 1000).toFixed(1)} s</span>
              </p>
              <p className="text-xs text-muted-foreground">
                {finished.healed_count} healed · {finished.total_tokens} LLM tokens
              </p>
              {finished.error && <p className="text-xs text-red-600">{finished.error}</p>}
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}

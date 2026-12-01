"use client";

import { useState } from "react";
import { Play } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { LiveViewport } from "@/components/live-viewport";
import { RunPanel } from "@/components/run-panel";
import { startPreview } from "@/lib/api";
import type { SiteVersion } from "@/lib/events";

const VERSIONS: { key: SiteVersion; label: string }[] = [
  { key: "v1", label: "V1 Baseline" },
  { key: "v2", label: "V2 Refactor" },
  { key: "v3", label: "V3 Redesign" },
];

export function PreviewDashboard() {
  const [version, setVersion] = useState<SiteVersion>("v1");
  const [runId, setRunId] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const onStart = async () => {
    setStarting(true);
    setError(null);
    try {
      setRunId(await startPreview(version));
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setStarting(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center gap-3">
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
        <Button onClick={onStart} disabled={starting}>
          <Play className="size-4" aria-hidden />
          {starting ? "Starting…" : "Start Preview"}
        </Button>
        {error && <p className="text-sm text-red-600">{error}</p>}
      </div>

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

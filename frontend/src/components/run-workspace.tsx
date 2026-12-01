"use client";

import { Play, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { LiveViewport } from "@/components/live-viewport";
import { RunHistory } from "@/components/run-history";
import { StepTimeline } from "@/components/step-timeline";
import { TelemetryPanel, computeTelemetry, telemetryFromSummary } from "@/components/telemetry";
import type { RunSummary, Workflow } from "@/lib/api";
import type { RunFinished, SiteVersion } from "@/lib/events";
import { useI18n, type Translate, type Formatters } from "@/lib/i18n";
import { useRunStream, type StepState } from "@/lib/use-run-stream";

const VERSIONS: SiteVersion[] = ["v1", "v2", "v3"];

export interface RunConfig {
  runId: string;
  version: SiteVersion;
  healing: boolean;
}

interface Props {
  workflows: Workflow[];
  workflowId: number | null;
  onWorkflow: (id: number) => void;
  version: SiteVersion;
  onVersion: (v: SiteVersion) => void;
  healing: boolean;
  onHealing: (on: boolean) => void;
  run: RunConfig | null;
  onRun: () => void;
  onReset: () => void;
  busy: boolean;
  history: RunSummary[];
  onFinished: (event: RunFinished) => void;
  error: string | null;
  onRetry: () => void;
}

function finding(
  t: Translate,
  fmt: Formatters,
  vLabel: string,
  run: RunConfig | null,
  steps: StepState[],
  total: number,
  finished: RunFinished | null,
  last: RunSummary | undefined,
  lastLabel: string,
): string {
  if (!run) {
    if (!last) return t("finding.none");
    const summary =
      last.status === "failed"
        ? t("summary.failed")
        : last.healed_count > 0
          ? t("summary.healed", { healed: last.healed_count, cost: fmt.usd(last.estimated_cost_usd) })
          : t("summary.fast");
    return t("finding.last", { version: lastLabel, summary });
  }
  const done = steps.filter((s) => s.result).length;
  if (!finished) return t("finding.running", { version: vLabel, done, total });
  const failed = steps.find((s) => s.result?.status === "failed");
  if (finished.status === "failed" || failed) {
    const step = failed?.description ?? "—";
    return t(run.healing ? "finding.failed" : "finding.failedNoHeal", { version: vLabel, step });
  }
  const cost = steps.reduce((sum, s) => sum + (s.result?.cost_usd ?? 0), 0);
  return finished.healed_count > 0
    ? t("finding.healed", { version: vLabel, total: steps.length, healed: finished.healed_count, cost: fmt.usd(cost) })
    : t("finding.fast", { version: vLabel, total: steps.length });
}

/** Everything that depends on one run. Mounted under `key={runId}` so a new run starts clean. */
export function RunWorkspace(props: Props) {
  const { t, fmt } = useI18n();
  const { workflows, workflowId, run, history } = props;
  const stream = useRunStream(run?.runId ?? null, props.onFinished);
  const workflow = workflows.find((w) => w.id === workflowId);
  const plan = workflow?.steps ?? [];
  const vLabel = (v: SiteVersion) => t(`version.${v}`);
  const running = run !== null && stream.finished === null;
  const telemetry = run
    ? computeTelemetry(stream.steps, plan.length, stream.finished)
    : history[0]
      ? telemetryFromSummary(history[0], plan.length)
      : null;
  const showingLast = !run && history[0] !== undefined;
  const telemetryCaption = showingLast ? t("kpi.lastRun") : t("kpi.thisRun");
  const telemetryMeta = showingLast ? fmt.ago(history[0].created_at) : undefined;
  const patched = plan.filter((s) => s.last_healed_at).length;
  const streamLabel = {
    connecting: t("viewport.connecting"),
    live: t("viewport.live"),
    closed: t("viewport.closed"),
    error: t("viewport.error"),
  }[stream.status];

  return (
    <div className="space-y-6 px-4 py-7 sm:px-8">
      {/* Title row: the screen's name, this run's finding, and the one job. */}
      <div className="flex flex-wrap items-end gap-x-6 gap-y-4">
        <div className="min-w-0 flex-1 basis-[420px]">
          <h1 className="text-[26px] font-semibold leading-8 tracking-[-0.01em]">{t("title")}</h1>
          <p className="mt-1.5 max-w-[880px] text-[14px] leading-[22px] text-[#c9cacf]" aria-live="polite">
            {finding(
              t,
              fmt,
              run ? vLabel(run.version) : "",
              run,
              stream.steps,
              plan.length,
              stream.finished,
              history[0],
              history[0] ? vLabel(history[0].target_version) : "",
            )}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <button
            type="button"
            role="switch"
            aria-checked={props.healing}
            onClick={() => props.onHealing(!props.healing)}
            disabled={running}
            className="mr-2 flex h-[34px] items-center gap-3 text-hf-muted hover:text-foreground aria-checked:text-foreground"
          >
            <span
              className={`relative h-4 w-7 rounded-full transition-colors ${props.healing ? "bg-hf-positive" : "bg-hf-control"}`}
              aria-hidden
            >
              <span
                className={`absolute left-0.5 top-0.5 size-3 rounded-full bg-white transition-transform ${props.healing ? "translate-x-3" : "translate-x-0"}`}
              />
            </span>
            {t("control.healing")}
          </button>
          <Button
            variant="outline"
            className="h-[34px] rounded-full px-4"
            onClick={props.onReset}
            disabled={props.busy || running || workflowId === null}
            title={t("control.resetHint")}
          >
            <RotateCcw aria-hidden />
            {t("control.reset")}
          </Button>
          <Button
            className="h-[34px] rounded-full px-5"
            onClick={props.onRun}
            disabled={props.busy || running || workflowId === null}
          >
            <Play aria-hidden />
            {running ? t("control.running") : t("control.run")}
          </Button>
        </div>
      </div>

      {/* Scope: what will run, against which site, and whether healing may step in. */}
      <div className="flex flex-wrap items-center gap-x-8 gap-y-3 border-b border-hf-border">
        <div role="radiogroup" aria-label={t("control.workflow")} className="flex flex-wrap gap-x-5">
          {workflows.map((w) => (
            <button
              key={w.id}
              type="button"
              role="radio"
              aria-checked={w.id === workflowId}
              onClick={() => props.onWorkflow(w.id)}
              disabled={running}
              className="hf-select h-10"
            >
              {w.name}
            </button>
          ))}
        </div>
        <span className="hidden h-4 w-px bg-hf-border lg:block" aria-hidden />
        <div role="radiogroup" aria-label={t("control.version")} className="flex flex-wrap gap-x-5">
          {VERSIONS.map((v) => (
            <button
              key={v}
              type="button"
              role="radio"
              aria-checked={v === props.version}
              onClick={() => props.onVersion(v)}
              disabled={running}
              className="hf-select h-10"
            >
              {vLabel(v)}
            </button>
          ))}
        </div>
      </div>

      {props.error && (
        <p role="alert" className="hf-panel flex items-center gap-3 px-5 py-3">
          <span className="size-1.5 rounded-full bg-hf-negative" aria-hidden />
          {props.error}
          <button type="button" className="ml-auto underline underline-offset-4" onClick={props.onRetry}>
            {t("error.retry")}
          </button>
        </p>
      )}

      {/* The answer (the browser itself) beside its evidence (figures and steps). */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1fr)_400px]">
        <section className="hf-panel p-4" aria-label={t("viewport.title")}>
          <header className="mb-3 flex items-center gap-3">
            <h2 className="text-[16px] font-semibold">{t("viewport.title")}</h2>
            {run && (
              <span className="flex items-center gap-2 text-[12px] text-hf-muted">
                <span
                  className={`size-1.5 rounded-full ${
                    stream.status === "live" ? "bg-hf-negative" : stream.status === "error" ? "bg-hf-negative" : "bg-hf-control"
                  }`}
                  aria-hidden
                />
                {streamLabel}
              </span>
            )}
            {run && (
              <span className="hf-num ml-auto truncate text-[12px] text-hf-muted">
                {vLabel(run.version)} · run {run.runId}
              </span>
            )}
          </header>
          <LiveViewport
            subscribeFrames={run ? stream.subscribeFrames : undefined}
            highlight={stream.highlight}
            highlightLabel={t("viewport.healed")}
            emptyText={run ? t("viewport.waiting") : t("viewport.idle")}
          />
        </section>

        {/* h-0 + min-h-full: the viewport alone sets the row height; the step list scrolls inside it. */}
        <div className="flex min-h-0 flex-col gap-6 xl:h-0 xl:min-h-full">
          <TelemetryPanel tm={telemetry} caption={telemetryCaption} meta={telemetryMeta} t={t} fmt={fmt} />
          <section className="hf-panel flex min-h-0 flex-1 flex-col" aria-label={t("steps.title")}>
            <header className="flex items-baseline justify-between px-5 pb-2 pt-4">
              <h2 className="text-[16px] font-semibold">{t("steps.title")}</h2>
              {run && telemetry && (
                <span className="hf-num text-[12px] text-hf-muted">
                  {telemetry.completed} / {plan.length}
                </span>
              )}
            </header>
            <div className="min-h-0 flex-1 overflow-y-auto max-xl:max-h-[520px]">
              <StepTimeline plan={plan} steps={stream.steps} t={t} fmt={fmt} />
            </div>
            <footer className="mt-auto border-t border-hf-rule px-5 py-3 text-[12px] text-hf-muted">
              {t("steps.footer", { total: plan.length, patched })}
            </footer>
          </section>
        </div>
      </div>

      <RunHistory runs={history} t={t} fmt={fmt} versionLabel={vLabel} />
    </div>
  );
}

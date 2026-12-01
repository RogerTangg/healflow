"use client";

import type { Formatters, Translate } from "@/lib/i18n";
import type { StepState } from "@/lib/use-run-stream";
import type { RunFinished } from "@/lib/events";
import type { RunSummary } from "@/lib/api";

export interface Telemetry {
  durationMs: number | null;
  completed: number;
  fast: number;
  healed: number;
  total: number;
  costUsd: number;
  tokens: number;
  compression: number | null;
  rawTokens: number | null;
  axTokens: number | null;
}

/** Every figure is computed from the step results as streamed, so the strip and the timeline always agree. */
export function computeTelemetry(steps: StepState[], total: number, finished: RunFinished | null): Telemetry {
  const results = steps.flatMap((s) => (s.result ? [s.result] : []));
  const distilled = results.filter((r) => r.raw_html_tokens && r.axtree_tokens);
  const raw = distilled.reduce((sum, r) => sum + (r.raw_html_tokens ?? 0), 0);
  const ax = distilled.reduce((sum, r) => sum + (r.axtree_tokens ?? 0), 0);
  return {
    durationMs: finished
      ? finished.total_duration_ms
      : results.length
        ? results.reduce((sum, r) => sum + r.duration_ms, 0)
        : null,
    completed: results.length,
    fast: results.filter((r) => r.mode === "FAST_PATH" && r.status === "success").length,
    healed: results.filter((r) => r.mode === "HEALING_PATH" && r.status === "success").length,
    total,
    costUsd: results.reduce((sum, r) => sum + r.cost_usd, 0),
    tokens: results.reduce((sum, r) => sum + r.llm_tokens, 0),
    compression: distilled.length ? 1 - ax / raw : null,
    rawTokens: distilled.length ? raw : null,
    axTokens: distilled.length ? ax : null,
  };
}

/** Idle screen: the last run's figures, from its stored step logs (no compression stored per run summary). */
export function telemetryFromSummary(run: RunSummary, total: number): Telemetry {
  return {
    durationMs: run.total_duration_ms,
    completed: run.steps.length,
    fast: run.steps.filter((s) => s.execution_mode === "FAST_PATH" && s.status === "success").length,
    healed: run.healed_count,
    total,
    costUsd: run.estimated_cost_usd,
    tokens: run.total_tokens,
    compression: null,
    rawTokens: null,
    axTokens: null,
  };
}

function Cell({ label, value, sub, wide }: { label: string; value: string | null; sub?: string; wide?: boolean }) {
  return (
    <div className={`bg-hf-surface px-5 py-4 ${wide ? "col-span-2" : ""}`}>
      <p className="text-hf-muted">{label}</p>
      <p className="hf-num mt-1 text-[20px] leading-7">
        {value ?? <span className="text-hf-muted" aria-label="—">—</span>}
      </p>
      {sub && <p className="hf-num mt-0.5 text-[12px] text-hf-muted">{sub}</p>}
    </div>
  );
}

export function TelemetryPanel({
  tm,
  caption,
  t,
  fmt,
}: {
  tm: Telemetry | null;
  caption: string;
  t: Translate;
  fmt: Formatters;
}) {
  const has = tm !== null && tm.completed > 0;
  return (
    <section
      aria-label={t("kpi.panel")}
      className="grid grid-cols-2 gap-px overflow-hidden rounded-[6px] border border-hf-border bg-hf-border shadow-[var(--hf-shadow)]"
    >
      <p className="col-span-2 bg-hf-surface px-5 pb-0 pt-3 text-[12px] text-hf-muted">{caption}</p>
      <Cell label={t("kpi.duration")} value={tm?.durationMs != null ? fmt.duration(tm.durationMs) : null} />
      <Cell
        label={t("kpi.hitRate")}
        value={has ? fmt.pct(tm.fast / tm.completed) : null}
        sub={has ? `${tm.fast} / ${tm.completed}` : undefined}
      />
      <Cell
        label={t("kpi.healed")}
        value={has ? String(tm.healed) : null}
        sub={tm ? t("kpi.stepsOf", { total: tm.total }) : undefined}
      />
      <Cell
        label={t("kpi.compression")}
        value={tm?.compression != null ? fmt.pct(tm.compression) : null}
        sub={
          tm?.rawTokens != null && tm.axTokens != null
            ? t("kpi.axtreeTokens", { raw: fmt.int(tm.rawTokens), ax: fmt.int(tm.axTokens) })
            : has
              ? t("kpi.noAxtree")
              : undefined
        }
      />
      <Cell
        wide
        label={t("kpi.cost")}
        value={has ? fmt.usd(tm.costUsd) : null}
        sub={has ? t("kpi.tokens", { tokens: fmt.int(tm.tokens) }) : undefined}
      />
    </section>
  );
}

"use client";

import type { RunSummary } from "@/lib/api";
import type { Formatters, Translate } from "@/lib/i18n";

const SEGMENT: Record<string, string> = {
  fast: "bg-hf-positive",
  healed: "bg-hf-warning",
  failed: "bg-hf-negative",
};

function segmentKind(s: RunSummary["steps"][number]) {
  if (s.status === "failed") return "failed";
  return s.execution_mode === "HEALING_PATH" ? "healed" : "fast";
}

/**
 * HealFlow's own chart: each run as a strip of its steps, each segment as long
 * as the step took, on one scale for the whole table. A healing run is long
 * and amber; the patched rerun below it collapses to a short green strip.
 */
function PathStrip({ run, scaleMs }: { run: RunSummary; scaleMs: number }) {
  return (
    <div className="flex h-2.5 w-full gap-[2px]" role="img" aria-label={run.steps.map(segmentKind).join(", ")}>
      {run.steps.map((s) => (
        <span
          key={s.step_id}
          className={`h-full flex-none rounded-[2px] ${SEGMENT[segmentKind(s)]}`}
          style={{ width: `max(3px, calc(${(s.duration_ms / scaleMs) * 100}% - 2px))` }}
          title={`${s.step_id} · ${Math.round(s.duration_ms)} ms`}
        />
      ))}
    </div>
  );
}

export function RunHistory({
  runs,
  t,
  fmt,
  versionLabel,
}: {
  runs: RunSummary[];
  t: Translate;
  fmt: Formatters;
  versionLabel: (v: RunSummary["target_version"]) => string;
}) {
  const scaleMs = Math.max(1, ...runs.map((r) => r.steps.reduce((sum, s) => sum + s.duration_ms, 0)));
  const result = (r: RunSummary) =>
    r.status === "completed"
      ? { cls: "hf-pill-positive", text: t("history.completed") }
      : r.status === "failed"
        ? { cls: "hf-pill-negative", text: t("history.failed") }
        : { cls: "hf-pill-neutral", text: t("history.running") };

  return (
    <section className="hf-panel">
      <header className="flex flex-wrap items-baseline gap-x-4 gap-y-1 px-5 pb-3 pt-4">
        <h2 className="text-[16px] font-semibold">{t("history.title")}</h2>
        <p className="text-[12px] text-hf-muted">{t("history.caption")}</p>
        <ul className="ml-auto flex items-center gap-4 text-[12px] text-hf-muted">
          {(["fast", "healed", "failed"] as const).map((k) => (
            <li key={k} className="flex items-center gap-1.5">
              <span className={`h-2.5 w-3 rounded-[2px] ${SEGMENT[k]}`} aria-hidden />
              {t(k === "fast" ? "history.legendFast" : k === "healed" ? "history.legendHealed" : "history.legendFailed")}
            </li>
          ))}
        </ul>
      </header>

      {runs.length === 0 ? (
        <p className="mx-5 mb-5 rounded-[4px] border border-dashed border-hf-control px-4 py-3 text-hf-muted">
          {t("history.empty")}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse">
            <thead>
              <tr className="text-left text-[12px] text-hf-muted">
                <th className="h-9 pl-5 font-normal">{t("history.time")}</th>
                <th className="font-normal">{t("history.version")}</th>
                <th className="font-normal">{t("history.healing")}</th>
                <th className="w-[38%] font-normal">{t("history.path")}</th>
                <th className="text-right font-normal">{t("history.duration")}</th>
                <th className="text-right font-normal">{t("history.tokens")}</th>
                <th className="text-right font-normal">{t("history.cost")}</th>
                <th className="pr-5 text-right font-normal">{t("history.result")}</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => {
                const res = result(r);
                return (
                  <tr key={r.run_id} className="h-[42px] border-t border-hf-rule">
                    <td className="pl-5 text-hf-muted">{fmt.ago(r.created_at)}</td>
                    <td>{versionLabel(r.target_version)}</td>
                    <td className="text-hf-muted">{r.enable_healing ? t("history.on") : t("history.off")}</td>
                    <td className="pr-6">
                      <PathStrip run={r} scaleMs={scaleMs} />
                    </td>
                    <td className="hf-num text-right">
                      {r.total_duration_ms != null ? fmt.duration(r.total_duration_ms) : <span className="text-hf-muted">—</span>}
                    </td>
                    <td className="hf-num text-right">{fmt.int(r.total_tokens)}</td>
                    <td className="hf-num text-right">{fmt.usd(r.estimated_cost_usd)}</td>
                    <td className="pr-5 text-right">
                      <span className={`hf-pill ${res.cls}`}>{res.text}</span>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

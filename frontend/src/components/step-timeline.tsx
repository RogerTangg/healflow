"use client";

import { CheckCircle2, Circle, Loader2, Wrench, XCircle } from "lucide-react";
import type { WorkflowStep } from "@/lib/api";
import type { Formatters, Translate } from "@/lib/i18n";
import type { StepState } from "@/lib/use-run-stream";

type Phase = "queued" | "running" | "healing" | "fast" | "healed" | "failed";

function phaseOf(step: StepState | undefined): Phase {
  if (!step) return "queued";
  if (step.result) {
    if (step.result.status === "failed") return "failed";
    return step.result.mode === "HEALING_PATH" ? "healed" : "fast";
  }
  return step.healing ? "healing" : "running";
}

const ICON: Record<Phase, React.ReactNode> = {
  queued: <Circle className="size-3.5 text-hf-control" aria-hidden />,
  running: <Loader2 className="size-3.5 animate-spin text-hf-accent" aria-hidden />,
  healing: <Wrench className="size-3.5 animate-pulse text-hf-warning" aria-hidden />,
  fast: <CheckCircle2 className="size-3.5 text-hf-positive" aria-hidden />,
  healed: <CheckCircle2 className="size-3.5 text-hf-warning" aria-hidden />,
  failed: <XCircle className="size-3.5 text-hf-negative" aria-hidden />,
};

const PILL: Record<Phase, string> = {
  queued: "hf-pill-neutral",
  running: "hf-pill-neutral",
  healing: "hf-pill-warning",
  fast: "hf-pill-positive",
  healed: "hf-pill-warning",
  failed: "hf-pill-negative",
};

/**
 * The workflow's steps in order. Steps not reached yet are listed as queued,
 * so the whole plan is visible before and during the run.
 */
export function StepTimeline({
  plan,
  steps,
  t,
  fmt,
}: {
  plan: WorkflowStep[];
  steps: StepState[];
  t: Translate;
  fmt: Formatters;
}) {
  const byId = new Map(steps.map((s) => [s.step_id, s]));
  const label: Record<Phase, string> = {
    queued: t("steps.queued"),
    running: t("steps.running"),
    healing: t("steps.healing"),
    fast: t("steps.fast"),
    healed: t("steps.healed"),
    failed: t("steps.failed"),
  };

  return (
    <ol className="divide-y divide-hf-rule">
      {plan.map((p) => {
        const s = byId.get(p.step_id);
        const phase = phaseOf(s);
        return (
          <li key={p.step_id} className="px-5 py-3">
            <div className="flex items-start gap-3">
              <span className="mt-[3px] flex-none">{ICON[phase]}</span>
              <div className="min-w-0 flex-1">
                <div className="flex items-baseline gap-3">
                  <p className={`min-w-0 flex-1 ${phase === "queued" ? "text-hf-muted" : ""}`}>{p.semantic_intent}</p>
                  {s?.result && (
                    <span className="hf-num flex-none text-[12px] text-hf-muted">{fmt.duration(s.result.duration_ms)}</span>
                  )}
                </div>
                <div className="mt-1 flex min-w-0 items-center gap-2">
                  <span className={`hf-pill ${PILL[phase]}`}>{label[phase]}</span>
                  <span className="hf-num min-w-0 truncate text-[12px] text-hf-muted">
                    {p.action} {s?.selector ?? p.selector}
                  </span>
                </div>

                {s?.healed && (
                  <div className="mt-3 space-y-2 rounded-[4px] bg-hf-raised p-3 text-[12px] leading-[18px]">
                    <dl className="grid grid-cols-[auto_1fr] items-baseline gap-x-3 gap-y-1">
                      <dt className="text-hf-muted">{t("steps.old")}</dt>
                      <dd className="hf-num truncate text-hf-muted line-through decoration-hf-negative">{s.healed.old_selector}</dd>
                      <dt className="text-hf-muted">{t("steps.new")}</dt>
                      <dd className="truncate text-[#7fd1ad]">
                        {s.healed.new_selector ? <span className="hf-num">{s.healed.new_selector}</span> : t("steps.noSelector")}
                      </dd>
                      <dt className="text-hf-muted">{t("steps.target")}</dt>
                      <dd className="truncate">
                        <span className="hf-num">{s.healed.target}</span>
                        <span className="text-hf-muted">
                          {" · "}
                          {fmt.int(s.healed.llm_tokens)} tokens
                          {s.healed.attempts > 1 && ` · ${t("steps.attempts", { n: s.healed.attempts })}`}
                        </span>
                      </dd>
                    </dl>
                    <div>
                      <p className="text-hf-muted">{t("steps.reasoning")}</p>
                      <p lang="en" className="mt-0.5">
                        {s.healed.reasoning}
                      </p>
                    </div>
                  </div>
                )}
                {phase === "healing" && s?.healing && (
                  <p className="mt-2 text-[12px] text-hf-muted">
                    {t("steps.trigger")}<span className="hf-num">{s.healing}</span>
                  </p>
                )}
                {s?.result?.error && <p className="hf-num mt-2 text-[12px] text-[#f07b8f]">{s.result.error}</p>}
              </div>
            </div>
          </li>
        );
      })}
    </ol>
  );
}

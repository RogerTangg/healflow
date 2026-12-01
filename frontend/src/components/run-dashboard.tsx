"use client";

import { useCallback, useEffect, useState } from "react";
import { RunWorkspace, type RunConfig } from "@/components/run-workspace";
import { TopBar } from "@/components/top-bar";
import { API_URL, listRuns, listWorkflows, resetWorkflow, runWorkflow, type RunSummary, type Workflow } from "@/lib/api";
import type { SiteVersion } from "@/lib/events";
import { useI18n } from "@/lib/i18n";

export function RunDashboard() {
  const { t } = useI18n();
  const [workflows, setWorkflows] = useState<Workflow[]>([]);
  const [workflowId, setWorkflowId] = useState<number | null>(null);
  const [version, setVersion] = useState<SiteVersion>("v1");
  const [healing, setHealing] = useState(true);
  const [run, setRun] = useState<RunConfig | null>(null);
  const [history, setHistory] = useState<RunSummary[]>([]);
  const [busy, setBusy] = useState(false);
  const [apiOnline, setApiOnline] = useState<boolean | null>(null);
  const [failed, setFailed] = useState(false);

  const loadWorkflows = useCallback(async () => {
    try {
      const list = await listWorkflows();
      setWorkflows(list);
      setWorkflowId((id) => id ?? list[0]?.id ?? null);
      setApiOnline(true);
      setFailed(false);
    } catch {
      setApiOnline(false);
      setFailed(true);
    }
  }, []);

  const loadHistory = useCallback(async (id: number) => {
    try {
      setHistory(await listRuns(id));
    } catch {
      setApiOnline(false);
    }
  }, []);

  useEffect(() => {
    // Initial load; the callbacks only set state after the request resolves.
    void loadWorkflows(); // eslint-disable-line react-hooks/set-state-in-effect
  }, [loadWorkflows]);

  useEffect(() => {
    if (workflowId !== null) void loadHistory(workflowId); // eslint-disable-line react-hooks/set-state-in-effect
  }, [workflowId, loadHistory]);

  const act = async (fn: () => Promise<void>) => {
    setBusy(true);
    try {
      await fn();
    } catch {
      setApiOnline(false);
      setFailed(true);
    } finally {
      setBusy(false);
    }
  };

  const onRun = () =>
    act(async () => {
      if (workflowId === null) return;
      const runId = await runWorkflow(workflowId, version, healing);
      setRun({ runId, version, healing });
      void loadHistory(workflowId);
    });

  const onReset = () =>
    act(async () => {
      if (workflowId === null) return;
      const updated = await resetWorkflow(workflowId);
      setWorkflows((ws) => ws.map((w) => (w.id === updated.id ? updated : w)));
    });

  // A finished run changes both the history and (after Auto-Patch) the workflow's selectors.
  const onFinished = useCallback(() => {
    void loadWorkflows();
    if (workflowId !== null) void loadHistory(workflowId);
  }, [loadWorkflows, loadHistory, workflowId]);

  const onWorkflow = (id: number) => {
    setWorkflowId(id);
    setRun(null);
  };

  return (
    <div className="min-h-dvh">
      <TopBar apiOnline={apiOnline} />
      <main>
        <RunWorkspace
          key={run?.runId ?? `idle-${workflowId}`}
          workflows={workflows}
          workflowId={workflowId}
          onWorkflow={onWorkflow}
          version={version}
          onVersion={setVersion}
          healing={healing}
          onHealing={setHealing}
          run={run}
          onRun={onRun}
          onReset={onReset}
          busy={busy}
          history={history}
          onFinished={onFinished}
          error={failed ? t("error.api", { url: API_URL }) : null}
          onRetry={() => void loadWorkflows()}
        />
      </main>
    </div>
  );
}

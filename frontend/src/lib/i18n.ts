"use client";

/**
 * Dashboard i18n: Traditional Chinese first, English as the alternative.
 *
 * The language lives in localStorage and is read through
 * useSyncExternalStore, so every component re-renders on a switch and the
 * server render (always zh-TW) never disagrees with the store's contract.
 *
 * Not translated on purpose: workflow names and step intents (experiment
 * data sent to the healer) and Claude's reasoning (kept in English).
 */
import { useCallback, useEffect, useMemo, useSyncExternalStore } from "react";

export type Lang = "zh-TW" | "en";

const zh = {
  "brand.tagline": "自我修復瀏覽器自動化",
  "scope.sandbox": "測試靶場",
  "lang.label": "介面語言",
  "api.online": "後端已連線",
  "api.offline": "後端未連線",

  "title": "執行監控",
  "finding.none": "尚無執行紀錄。選擇工作流與網站版本後開始第一次執行。",
  "finding.last": "上次執行：{version}，{summary}",
  "finding.running": "執行中：{version}，已完成 {done} / {total} 步。",
  "finding.healed": "{version}：{total} 步中有 {healed} 步由 Claude 修復，花費 {cost}；下次執行將直接走 Fast Path。",
  "finding.fast": "{version}：{total} 步全部走 Fast Path，沒有呼叫 LLM。",
  "finding.failed": "{version}：在「{step}」失敗。",
  "finding.failedNoHeal": "{version}：在「{step}」失敗；這次執行未啟用自我修復。",
  "summary.healed": "{healed} 步修復，花費 {cost}。",
  "summary.fast": "全部走 Fast Path。",
  "summary.failed": "執行失敗。",

  "control.workflow": "工作流",
  "control.version": "網站版本",
  "control.healing": "自我修復",
  "control.run": "執行",
  "control.running": "執行中…",
  "control.reset": "重設 selector",
  "control.resetHint": "還原為 V1 初始 selector",

  "version.v1": "V1 基準版",
  "version.v2": "V2 DOM 重構",
  "version.v3": "V3 UI 改版",

  "kpi.panel": "本次執行遙測",
  "kpi.thisRun": "本次執行",
  "kpi.lastRun": "上次執行",
  "kpi.avgStep": "每步平均 {avg}",
  "kpi.duration": "總耗時",
  "kpi.hitRate": "Fast Path 命中率",
  "kpi.healed": "已修復步驟",
  "kpi.compression": "AXTree 壓縮率",
  "kpi.cost": "LLM 預估費用",
  "kpi.stepsOf": "共 {total} 步",
  "kpi.tokens": "{tokens} tokens",
  "kpi.noAxtree": "未擷取 AXTree",
  "kpi.axtreeTokens": "{raw} → {ax} tokens",

  "viewport.title": "即時畫面",
  "viewport.connecting": "連線中",
  "viewport.live": "直播中",
  "viewport.closed": "已結束",
  "viewport.error": "連線錯誤",
  "viewport.idle": "按「執行」後，這裡會串流無頭瀏覽器的即時畫面。",
  "viewport.waiting": "等待第一個畫面…",
  "viewport.healed": "已修復",

  "steps.title": "步驟",
  "steps.queued": "等待中",
  "steps.running": "執行中",
  "steps.fast": "Fast Path",
  "steps.healing": "修復中",
  "steps.healed": "已修復",
  "steps.failed": "失敗",
  "steps.old": "原 selector",
  "steps.new": "新 selector",
  "steps.noSelector": "無穩定 selector",
  "steps.target": "選中元素",
  "steps.reasoning": "AI 推理（英文）",
  "steps.attempts": "{n} 次嘗試",
  "steps.trigger": "Fast Path 失敗原因：",
  "steps.footer": "共 {total} 步 · 已 Auto-Patch {patched} 步",

  "history.title": "執行紀錄",
  "history.caption": "每一段是一個步驟，長度代表耗時；同一張表內比例相同。",
  "history.time": "時間",
  "history.version": "版本",
  "history.healing": "修復",
  "history.path": "路徑",
  "history.duration": "耗時",
  "history.tokens": "Tokens",
  "history.cost": "費用",
  "history.result": "結果",
  "history.on": "開",
  "history.off": "關",
  "history.completed": "完成",
  "history.failed": "失敗",
  "history.running": "執行中",
  "history.empty": "這個工作流還沒有執行紀錄。",
  "history.legendFast": "Fast Path",
  "history.legendHealed": "已修復",
  "history.legendFailed": "失敗",

  "error.api": "無法連線到後端（{url}）。",
  "error.retry": "重試",
} as const;

type Key = keyof typeof zh;

const en: Record<Key, string> = {
  "brand.tagline": "Self-healing browser automation",
  "scope.sandbox": "Sandbox",
  "lang.label": "Interface language",
  "api.online": "API connected",
  "api.offline": "API offline",

  "title": "Runs",
  "finding.none": "No runs yet. Pick a workflow and a site version to start the first one.",
  "finding.last": "Last run: {version}, {summary}",
  "finding.running": "Running: {version}, {done} of {total} steps done.",
  "finding.healed": "{version}: Claude healed {healed} of {total} steps for {cost}; the next run goes straight to the Fast Path.",
  "finding.fast": "{version}: all {total} steps ran on the Fast Path, with no LLM calls.",
  "finding.failed": "{version}: failed at “{step}”.",
  "finding.failedNoHeal": "{version}: failed at “{step}”; self-healing was off for this run.",
  "summary.healed": "{healed} steps healed for {cost}.",
  "summary.fast": "all on the Fast Path.",
  "summary.failed": "failed.",

  "control.workflow": "Workflow",
  "control.version": "Site version",
  "control.healing": "Self-healing",
  "control.run": "Run",
  "control.running": "Running…",
  "control.reset": "Reset selectors",
  "control.resetHint": "Restore the original V1 selectors",

  "version.v1": "V1 Baseline",
  "version.v2": "V2 Refactor",
  "version.v3": "V3 Redesign",

  "kpi.panel": "This run's telemetry",
  "kpi.thisRun": "This run",
  "kpi.lastRun": "Last run",
  "kpi.avgStep": "{avg} per step on average",
  "kpi.duration": "Duration",
  "kpi.hitRate": "Fast Path hit rate",
  "kpi.healed": "Healed steps",
  "kpi.compression": "AXTree compression",
  "kpi.cost": "Est. LLM cost",
  "kpi.stepsOf": "of {total} steps",
  "kpi.tokens": "{tokens} tokens",
  "kpi.noAxtree": "No AXTree captured",
  "kpi.axtreeTokens": "{raw} → {ax} tokens",

  "viewport.title": "Live viewport",
  "viewport.connecting": "Connecting",
  "viewport.live": "Live",
  "viewport.closed": "Ended",
  "viewport.error": "Connection error",
  "viewport.idle": "The headless browser streams here once a run starts.",
  "viewport.waiting": "Waiting for the first frame…",
  "viewport.healed": "HEALED",

  "steps.title": "Steps",
  "steps.queued": "Queued",
  "steps.running": "Running",
  "steps.fast": "Fast Path",
  "steps.healing": "Healing",
  "steps.healed": "Healed",
  "steps.failed": "Failed",
  "steps.old": "Old selector",
  "steps.new": "New selector",
  "steps.noSelector": "No stable selector",
  "steps.target": "Target",
  "steps.reasoning": "AI reasoning",
  "steps.attempts": "{n} attempts",
  "steps.trigger": "Fast Path failure: ",
  "steps.footer": "{total} steps · {patched} auto-patched",

  "history.title": "Run history",
  "history.caption": "Each segment is a step and its length is the time it took, on one scale for the whole table.",
  "history.time": "Time",
  "history.version": "Version",
  "history.healing": "Healing",
  "history.path": "Path",
  "history.duration": "Duration",
  "history.tokens": "Tokens",
  "history.cost": "Cost",
  "history.result": "Result",
  "history.on": "On",
  "history.off": "Off",
  "history.completed": "Completed",
  "history.failed": "Failed",
  "history.running": "Running",
  "history.empty": "No runs for this workflow yet.",
  "history.legendFast": "Fast Path",
  "history.legendHealed": "Healed",
  "history.legendFailed": "Failed",

  "error.api": "Can't reach the API at {url}.",
  "error.retry": "Retry",
};

const DICT: Record<Lang, Record<Key, string>> = { "zh-TW": zh, en };
const STORAGE_KEY = "healflow-lang";
const CHANGE_EVENT = "healflow-lang-change";

function subscribe(onChange: () => void) {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

const getSnapshot = (): Lang => (localStorage.getItem(STORAGE_KEY) === "en" ? "en" : "zh-TW");
const getServerSnapshot = (): Lang => "zh-TW";

export function setLang(lang: Lang) {
  localStorage.setItem(STORAGE_KEY, lang);
  window.dispatchEvent(new Event(CHANGE_EVENT));
}

export type Translate = (key: Key, vars?: Record<string, string | number>) => string;

function makeFormatters(lang: Lang) {
  const locale = lang === "en" ? "en-US" : "zh-TW";
  const int = new Intl.NumberFormat(locale);
  const rel = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  return {
    int: (n: number) => int.format(Math.round(n)),
    /** Durations: "182 ms" under a second, "2.4 s" above. */
    duration: (ms: number) => (ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`),
    /** Healing costs are fractions of a cent, so four decimals throughout. */
    usd: (n: number) => `$${n.toFixed(4)}`,
    pct: (ratio: number) => `${(ratio * 100).toFixed(1)}%`,
    ago: (iso: string) => {
      const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
      if (Math.abs(seconds) < 60) return rel.format(seconds, "second");
      if (Math.abs(seconds) < 3600) return rel.format(Math.round(seconds / 60), "minute");
      if (Math.abs(seconds) < 86400) return rel.format(Math.round(seconds / 3600), "hour");
      return rel.format(Math.round(seconds / 86400), "day");
    },
  };
}

export type Formatters = ReturnType<typeof makeFormatters>;

export function useI18n() {
  const lang = useSyncExternalStore(subscribe, getSnapshot, getServerSnapshot);

  useEffect(() => {
    document.documentElement.lang = lang === "en" ? "en" : "zh-Hant-TW";
  }, [lang]);

  const t = useCallback<Translate>(
    (key, vars) => DICT[lang][key].replace(/\{(\w+)\}/g, (_, name: string) => String(vars?.[name] ?? `{${name}}`)),
    [lang],
  );
  const fmt = useMemo(() => makeFormatters(lang), [lang]);
  return { lang, t, fmt, setLang };
}

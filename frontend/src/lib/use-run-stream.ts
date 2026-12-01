"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { WS_URL } from "./api";
import type {
  RunEvent,
  RunFinished,
  ScreencastFrame,
  StepCompleted,
  StepHealed,
  StepStarted,
} from "./events";

export type StreamStatus = "connecting" | "live" | "closed" | "error";

export interface StepState extends StepStarted {
  healing?: string; // Fast Path failure that triggered healing
  healed?: StepHealed;
  result?: StepCompleted;
}

type FrameListener = (frame: ScreencastFrame) => void;

/**
 * Subscribes to `/ws/runs/{runId}`. Mount it under `key={runId}` so a new run
 * starts from fresh state.
 *
 * Frames bypass React state: they go straight to listeners (the viewport
 * paints them on an <img>), so 20+ fps doesn't re-render the whole page.
 */
export function useRunStream(runId: string) {
  const [status, setStatus] = useState<StreamStatus>("connecting");
  const [steps, setSteps] = useState<StepState[]>([]);
  const [finished, setFinished] = useState<RunFinished | null>(null);
  const listeners = useRef(new Set<FrameListener>());

  useEffect(() => {
    const ws = new WebSocket(`${WS_URL}/ws/runs/${runId}`);
    const patch = (stepId: string, update: Partial<StepState>) =>
      setSteps((prev) => prev.map((s) => (s.step_id === stepId ? { ...s, ...update } : s)));

    ws.onopen = () => setStatus("live");
    ws.onerror = () => setStatus("error");
    ws.onclose = () => setStatus((s) => (s === "error" ? s : "closed"));
    ws.onmessage = (msg) => {
      const event = JSON.parse(msg.data as string) as RunEvent;
      switch (event.type) {
        case "screencast_frame":
          listeners.current.forEach((fn) => fn(event));
          break;
        case "step_started":
          setSteps((prev) => [...prev, event]);
          break;
        case "step_healing":
          patch(event.step_id, { healing: event.reason });
          break;
        case "step_healed":
          patch(event.step_id, { healed: event });
          break;
        case "step_completed":
          patch(event.step_id, { result: event });
          break;
        case "run_finished":
          setFinished(event);
          break;
      }
    };
    return () => ws.close();
  }, [runId]);

  const subscribeFrames = useCallback((fn: FrameListener) => {
    listeners.current.add(fn);
    return () => {
      listeners.current.delete(fn);
    };
  }, []);

  return { status, steps, finished, subscribeFrames };
}

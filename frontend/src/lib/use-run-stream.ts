"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { WS_URL } from "./api";
import type {
  BoundingBox,
  RunEvent,
  RunFinished,
  ScreencastFrame,
  StepCompleted,
  StepHealed,
  StepStarted,
} from "./events";

export type StreamStatus = "connecting" | "live" | "closed" | "error";

export interface StepState extends StepStarted {
  healing?: string; // the Fast Path failure that triggered healing
  healed?: StepHealed;
  result?: StepCompleted;
}

export interface Highlight {
  bbox: BoundingBox;
  stepId: string;
  key: number; // changes on every heal so the overlay restarts
}

type FrameListener = (frame: ScreencastFrame) => void;

// Fallback only: the box normally clears when the next step starts or the run ends.
const HIGHLIGHT_MAX_MS = 4000;

/**
 * Subscribes to `/ws/runs/{runId}`; with `null` it stays idle. Callers mount
 * consumers under `key={runId}` so a new run starts from fresh state.
 *
 * Frames bypass React state: they go straight to listeners (the viewport
 * paints them on an <img>), so 20+ fps doesn't re-render the whole page.
 */
export function useRunStream(runId: string | null, onFinished?: (event: RunFinished) => void) {
  const [status, setStatus] = useState<StreamStatus>("connecting");
  const [steps, setSteps] = useState<StepState[]>([]);
  const [finished, setFinished] = useState<RunFinished | null>(null);
  const [highlight, setHighlight] = useState<Highlight | null>(null);
  const listeners = useRef(new Set<FrameListener>());
  const finishedRef = useRef(onFinished);

  useEffect(() => {
    finishedRef.current = onFinished;
  }, [onFinished]);

  useEffect(() => {
    if (!runId) return;
    const ws = new WebSocket(`${WS_URL}/ws/runs/${runId}`);
    let clearTimer: ReturnType<typeof setTimeout> | undefined;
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
          // The page has moved on: drop the previous step's box.
          setHighlight((h) => (h && h.stepId !== event.step_id ? null : h));
          break;
        case "step_healing":
          patch(event.step_id, { healing: event.reason });
          break;
        case "step_heal_target":
          // Sent before the healer acts, while the element is still where the box says.
          if (event.bbox) {
            const bbox = event.bbox;
            setHighlight({ bbox, stepId: event.step_id, key: Date.now() });
            clearTimeout(clearTimer);
            clearTimer = setTimeout(() => setHighlight(null), HIGHLIGHT_MAX_MS);
          }
          break;
        case "step_healed":
          patch(event.step_id, { healed: event });
          break;
        case "step_completed":
          patch(event.step_id, { result: event });
          break;
        case "run_finished":
          setHighlight(null);
          setFinished(event);
          finishedRef.current?.(event);
          break;
      }
    };
    return () => {
      clearTimeout(clearTimer);
      ws.close();
    };
  }, [runId]);

  const subscribeFrames = useCallback((fn: FrameListener) => {
    listeners.current.add(fn);
    return () => {
      listeners.current.delete(fn);
    };
  }, []);

  return { status, steps, finished, highlight, subscribeFrames };
}

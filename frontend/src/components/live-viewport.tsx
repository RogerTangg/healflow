"use client";

import { useEffect, useRef, useState } from "react";
import type { ScreencastFrame } from "@/lib/events";
import type { Highlight } from "@/lib/use-run-stream";

interface Props {
  subscribeFrames?: (fn: (frame: ScreencastFrame) => void) => () => void;
  highlight?: Highlight | null;
  highlightLabel: string;
  emptyText: string;
}

/**
 * Paints CDP screencast frames (at most one paint per animation frame) and
 * outlines the element the healer just acted on. The box arrives in the
 * headless viewport's CSS pixels, which are the frame's own coordinates, so
 * it is placed in percentages of the frame and scales with the image.
 */
export function LiveViewport({ subscribeFrames, highlight, highlightLabel, emptyText }: Props) {
  const imgRef = useRef<HTMLImageElement>(null);
  const [size, setSize] = useState<{ width: number; height: number } | null>(null);

  useEffect(() => {
    if (!subscribeFrames) return;
    let latest: ScreencastFrame | null = null;
    let raf = 0;
    const unsubscribe = subscribeFrames((frame) => {
      latest = frame;
      setSize((s) => (s && s.width === frame.width && s.height === frame.height ? s : { width: frame.width, height: frame.height }));
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        if (imgRef.current && latest) imgRef.current.src = `data:image/jpeg;base64,${latest.data}`;
      });
    });
    return () => {
      unsubscribe();
      cancelAnimationFrame(raf);
    };
  }, [subscribeFrames]);

  const box = highlight && size ? highlight.bbox : null;

  return (
    <div
      className="relative w-full overflow-hidden rounded-[4px] bg-hf-ground"
      style={{ aspectRatio: size ? `${size.width} / ${size.height}` : "16 / 10" }}
    >
      {/* eslint-disable-next-line @next/next/no-img-element -- data: URLs updated per frame */}
      <img ref={imgRef} alt="" aria-hidden className={size ? "absolute inset-0 size-full" : "hidden"} />
      {!size && (
        <p className="absolute inset-0 flex items-center justify-center px-6 text-center text-hf-muted">{emptyText}</p>
      )}
      {box && size && (
        <div
          key={highlight?.key}
          className="pointer-events-none absolute animate-in fade-in zoom-in-95 duration-200"
          style={{
            left: `${((box.x - 4) / size.width) * 100}%`,
            top: `${((box.y - 4) / size.height) * 100}%`,
            width: `${((box.width + 8) / size.width) * 100}%`,
            height: `${((box.height + 8) / size.height) * 100}%`,
          }}
        >
          <div className="absolute inset-0 rounded-[3px] border-2 border-hf-negative" />
          {/* Pinned to the top-right corner, on the border: form labels usually sit top-left. */}
          <span className="absolute -top-2.5 right-1 rounded-[3px] bg-hf-negative px-1.5 py-0.5 text-[11px] font-semibold leading-4 text-white">
            {highlightLabel}
          </span>
        </div>
      )}
    </div>
  );
}

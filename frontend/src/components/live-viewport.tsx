"use client";

import { useEffect, useRef, useState } from "react";
import { MonitorPlay } from "lucide-react";
import type { ScreencastFrame } from "@/lib/events";

interface Props {
  subscribeFrames?: (fn: (frame: ScreencastFrame) => void) => () => void;
}

/**
 * Paints CDP screencast frames. At most one paint per animation frame:
 * frames arriving faster than the display refresh are skipped.
 */
export function LiveViewport({ subscribeFrames }: Props) {
  const imgRef = useRef<HTMLImageElement>(null);
  const [hasFrame, setHasFrame] = useState(false);

  useEffect(() => {
    if (!subscribeFrames) return;
    let latest: ScreencastFrame | null = null;
    let raf = 0;
    const unsubscribe = subscribeFrames((frame) => {
      latest = frame;
      setHasFrame(true);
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

  return (
    <div className="relative aspect-[16/10] w-full overflow-hidden rounded-lg border bg-muted">
      {/* eslint-disable-next-line @next/next/no-img-element -- data: URLs updated per frame */}
      <img ref={imgRef} alt="Live headless browser" className={hasFrame ? "size-full object-contain" : "hidden"} />
      {!hasFrame && (
        <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 text-sm text-muted-foreground">
          <MonitorPlay className="size-8" aria-hidden />
          {subscribeFrames ? "Waiting for first frame…" : "Start a run to see the headless browser"}
        </div>
      )}
    </div>
  );
}

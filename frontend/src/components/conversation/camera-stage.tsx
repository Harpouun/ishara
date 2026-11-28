"use client";

import type { RefObject } from "react";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";
import type { DeafPhase } from "./deaf-state";

/**
 * The deaf person's own image, mirrored like a mirror so raising the right hand raises the hand on the right.
 * The video element is always mounted because the camera stream is attached to it before LiveKit starts.
 */
export function CameraStage({
  videoRef,
  phase,
  fill = false,
}: {
  videoRef: RefObject<HTMLVideoElement | null>;
  phase: DeafPhase["kind"];
  /** Fill the available height on narrow screens instead of keeping a 3:4 box. */
  fill?: boolean;
}) {
  const t = useT();
  const live = phase === "signing";
  const showGuide = phase === "ready" || phase === "waiting_worker" || phase === "nothing" || phase === "worker_error";
  const hidden = phase === "camera_failed";

  return (
    <figure
      className={cn(
        "relative w-full overflow-hidden rounded-tile bg-ink transition-[box-shadow] duration-300",
        fill ? "min-h-0 flex-1 @2xl/deaf:aspect-[3/4] @2xl/deaf:flex-none" : "aspect-[3/4]",
        live && "live-ring ring-4 ring-signal",
        hidden && "hidden",
      )}
    >
      <video
        ref={videoRef}
        muted
        playsInline
        autoPlay
        aria-label={t.camera.preview}
        className="size-full -scale-x-100 object-cover"
      />
      {showGuide && <FrameGuide label={t.signing.frameGuide} />}
      {live && (
        <span className="absolute inset-x-0 bottom-0 flex items-center justify-center gap-2 bg-signal py-1.5 text-sm font-semibold text-on-signal">
          {t.signing.active}
        </span>
      )}
      <figcaption className="sr-only">{t.camera.preview}</figcaption>
    </figure>
  );
}

/** Corner marks for where the head and hands should be: the recogniser needs both in view. */
function FrameGuide({ label }: { label: string }) {
  const corner = "absolute size-7 border-paper/90";
  return (
    <div aria-hidden className="pointer-events-none absolute inset-[9%]">
      <span className={cn(corner, "start-0 top-0 rounded-ss-lg border-s-[3px] border-t-[3px]")} />
      <span className={cn(corner, "end-0 top-0 rounded-se-lg border-e-[3px] border-t-[3px]")} />
      <span className={cn(corner, "bottom-0 start-0 rounded-es-lg border-b-[3px] border-s-[3px]")} />
      <span className={cn(corner, "bottom-0 end-0 rounded-ee-lg border-b-[3px] border-e-[3px]")} />
      <span className="absolute inset-x-0 -bottom-1 translate-y-full text-center text-xs font-medium text-paper/90">{label}</span>
    </div>
  );
}

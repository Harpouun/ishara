"use client";

import type { RefObject } from "react";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";
import type { DeafPhase } from "./deaf-state";

/**
 * The deaf person's own image, full-bleed like every camera app, mirrored so raising the right hand
 * raises the hand on the right. The video element is always mounted: the camera stream is attached to
 * it before LiveKit starts, and remounting it would drop the stream.
 */
export function CameraStage({
  videoRef,
  phase,
  guide,
}: {
  videoRef: RefObject<HTMLVideoElement | null>;
  phase: DeafPhase["kind"];
  /** Framing corners, shown only while the person is about to record. */
  guide: boolean;
}) {
  const t = useT();
  const live = phase === "recording";

  return (
    <figure className={cn("absolute inset-0 m-0 bg-ink", phase === "camera_failed" && "invisible")}>
      <video ref={videoRef} muted playsInline autoPlay aria-label={t.camera.preview} className="size-full -scale-x-100 object-cover" />
      {/* Recording: the whole frame takes the record colour at its edge, like a camera app. */}
      <span aria-hidden className={cn("pointer-events-none absolute inset-0 transition-[box-shadow] duration-300", live && "shadow-[inset_0_0_0_6px_var(--color-signal)]")} />
      {guide && <FrameGuide />}
      <figcaption className="sr-only">{t.camera.preview}</figcaption>
    </figure>
  );
}

/** Corner marks for where the head and hands should be: the recogniser needs both in view. */
function FrameGuide() {
  const corner = "absolute size-10 border-white/85";
  return (
    <div aria-hidden className="pointer-events-none absolute inset-x-[10%] top-[16%] bottom-[30%]">
      <span className={cn(corner, "start-0 top-0 rounded-ss-2xl border-s-[3px] border-t-[3px]")} />
      <span className={cn(corner, "end-0 top-0 rounded-se-2xl border-e-[3px] border-t-[3px]")} />
      <span className={cn(corner, "bottom-0 start-0 rounded-es-2xl border-b-[3px] border-s-[3px]")} />
      <span className={cn(corner, "bottom-0 end-0 rounded-ee-2xl border-b-[3px] border-e-[3px]")} />
    </div>
  );
}

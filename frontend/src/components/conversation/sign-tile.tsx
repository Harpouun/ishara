"use client";

import { Hand } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { clipUrl } from "@/lib/settings";
import { cn } from "@/lib/utils";

/** How long a sign without a clip stays highlighted in a sequence. */
const STILL_HOLD_MS = 900;

/**
 * One sign, shown the way the deaf person knows it: a clip of the sign itself. In a sequence only the
 * `playing` tile runs its clip (once) and is ringed, so the message reads in order; `onDone` hands over
 * to the next. The gloss is a small caption for people who read; without a clip the tile shows a hand.
 */
export function SignTile({
  glossId,
  gloss,
  size = "md",
  playing,
  onDone,
  ring = null,
  className,
}: {
  glossId: string;
  gloss: string;
  /** sm: live tiles over the camera, md: the review row (up to 112 px). */
  size?: "sm" | "md";
  /** Part of a sequence: true while it is this tile's turn. Undefined = loop on its own. */
  playing?: boolean;
  onDone?: () => void;
  /** Ring on the tile only (never the caption): doubtful (ink) or picked (record-red). */
  ring?: "doubt" | "picked" | null;
  className?: string;
}) {
  const src = clipUrl(glossId);
  const [failed, setFailed] = useState(false);
  const showClip = src !== null && !failed;
  const videoRef = useRef<HTMLVideoElement>(null);
  const inSequence = playing !== undefined;

  useEffect(() => {
    if (!inSequence) return;
    const video = videoRef.current;
    if (playing && video && showClip) {
      video.currentTime = 0;
      void video.play().catch(() => onDone?.());
      return;
    }
    if (playing) {
      const id = setTimeout(() => onDone?.(), STILL_HOLD_MS);
      return () => clearTimeout(id);
    }
    video?.pause();
  }, [playing, inSequence, showClip, onDone]);

  return (
    <span className={cn("flex flex-col items-center gap-1.5", className)}>
      <span
        className={cn(
          "relative grid place-items-center overflow-hidden bg-ink-raised text-paper transition-transform duration-200 ease-[var(--ease-standard)]",
          // Scales with the screen so three signs always fit side by side, up to 112 px.
          size === "md" ? "size-[min(26vw,7rem)] rounded-[20px]" : "size-16 rounded-2xl",
          playing && "scale-[1.06] shadow-[0_0_0_4px_var(--color-surface),0_10px_24px_rgb(14_14_17/0.28)]",
          !playing && ring === "doubt" && "shadow-[0_0_0_3px_var(--color-paper),0_0_0_6px_var(--color-ink)]",
          !playing && ring === "picked" && "shadow-[0_0_0_3px_var(--color-paper),0_0_0_6px_var(--color-signal)]",
        )}
      >
        {showClip ? (
          <video
            ref={videoRef}
            // #t=0.1 makes the browser decode a first frame, so a waiting tile shows the signer, not black.
            src={`${src}#t=0.1`}
            muted
            playsInline
            loop={!inSequence}
            autoPlay={!inSequence}
            preload="auto"
            aria-hidden
            onEnded={() => inSequence && onDone?.()}
            onError={() => setFailed(true)}
            className="size-full object-cover"
          />
        ) : (
          <Hand aria-hidden className={size === "md" ? "size-12" : "size-8"} strokeWidth={1.75} />
        )}
      </span>
      <span className={cn("truncate font-semibold", size === "md" ? "max-w-[min(26vw,7rem)] text-base" : "max-w-16 text-sm")}>{gloss}</span>
    </span>
  );
}

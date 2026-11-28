"use client";

import { Hand } from "lucide-react";
import { useState } from "react";
import { clipUrl } from "@/lib/settings";
import { cn } from "@/lib/utils";

/**
 * One sign, shown the way the deaf person knows it: a short looping clip of the sign itself.
 * The written gloss is only a small caption for people who read; when a clip is missing the tile
 * still shows a hand and the word, so it never turns blank.
 */
export function SignTile({
  glossId,
  gloss,
  size = "md",
  className,
}: {
  glossId: string;
  gloss: string;
  /** sm: live tiles over the camera, md: the review row (112 px). */
  size?: "sm" | "md";
  className?: string;
}) {
  const src = clipUrl(glossId);
  const [failed, setFailed] = useState(false);
  const showClip = src !== null && !failed;

  return (
    <span className={cn("flex flex-col items-center gap-1.5", className)}>
      <span
        className={cn(
          "relative grid place-items-center overflow-hidden bg-ink-raised text-paper",
          // Scales with the screen so three signs always fit side by side, up to 112 px.
          size === "md" ? "size-[min(26vw,7rem)] rounded-[20px]" : "size-16 rounded-2xl",
        )}
      >
        {showClip ? (
          <video src={src} muted loop autoPlay playsInline preload="metadata" aria-hidden onError={() => setFailed(true)} className="size-full object-cover" />
        ) : (
          <Hand aria-hidden className={size === "md" ? "size-12" : "size-8"} strokeWidth={1.75} />
        )}
      </span>
      <span className={cn("truncate font-semibold", size === "md" ? "max-w-[min(26vw,7rem)] text-base" : "max-w-16 text-sm")}>{gloss}</span>
    </span>
  );
}

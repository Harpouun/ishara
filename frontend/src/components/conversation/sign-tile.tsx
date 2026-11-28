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
  size?: "md" | "lg";
  className?: string;
}) {
  const src = clipUrl(glossId);
  const [failed, setFailed] = useState(false);
  const showClip = src !== null && !failed;

  return (
    <span className={cn("flex flex-col items-center gap-1", className)}>
      <span
        className={cn(
          "relative grid place-items-center overflow-hidden rounded-xl bg-ink text-paper",
          size === "lg" ? "size-28" : "size-20",
        )}
      >
        {showClip ? (
          <video
            src={src}
            muted
            loop
            autoPlay
            playsInline
            preload="metadata"
            aria-hidden
            onError={() => setFailed(true)}
            className="size-full object-cover"
          />
        ) : (
          <Hand aria-hidden className={size === "lg" ? "size-14" : "size-10"} strokeWidth={1.75} />
        )}
      </span>
      <span className="max-w-20 truncate text-base font-medium">{gloss}</span>
    </span>
  );
}

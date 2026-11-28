"use client";

import { Hand, Rabbit, RotateCcw, Snail, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { IconButton } from "@/components/ui/icon-button";
import type { GlossResponse } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { CLIPS } from "@/lib/settings";
import { cn } from "@/lib/utils";

/**
 * Plays the staff member's reply as sign clips back to back: the clips are the message, the written
 * words are a small caption for people who read. A clip that fails to load shows a hand and its word
 * for a moment, so the reply never stalls on one missing file.
 */
export function ClipPlayer({ gloss, onClose }: { gloss: GlossResponse; onClose(): void }) {
  const t = useT();
  const [index, setIndex] = useState(0);
  const [run, setRun] = useState(0);
  const [missing, setMissing] = useState(false);
  const [speed, setSpeed] = useState<(typeof CLIPS.speeds)[number]>(CLIPS.speeds[0]);
  const videoRef = useRef<HTMLVideoElement>(null);
  const signs = gloss.signs;
  const finished = index >= signs.length;
  const current = finished ? null : signs[index];

  useEffect(() => {
    if (videoRef.current) videoRef.current.playbackRate = speed;
  }, [speed, index, run]);

  useEffect(() => {
    if (!missing) return;
    const id = setTimeout(() => {
      setMissing(false);
      setIndex((i) => i + 1);
    }, CLIPS.missingClipHoldMs / speed);
    return () => clearTimeout(id);
  }, [missing, speed]);

  const replay = () => {
    setMissing(false);
    setIndex(0);
    setRun((r) => r + 1);
  };
  const slow = speed !== 1;

  return (
    <section aria-label={t.reply.title} className="flex flex-col gap-3 [&>*]:shrink-0">
      {signs.length > 0 && (
        <>
          <div className="relative aspect-[4/3] w-full overflow-hidden rounded-tile bg-ink text-paper">
            {current && !missing && (
              <video
                key={`${run}-${index}`}
                ref={videoRef}
                src={current.clip_url}
                muted
                playsInline
                autoPlay
                preload="auto"
                onEnded={() => setIndex((i) => i + 1)}
                onError={() => setMissing(true)}
                className="size-full object-contain"
              />
            )}
            {missing && current && (
              <div className="absolute inset-0 flex flex-col items-center justify-center gap-2 p-4 text-center">
                <Hand aria-hidden className="size-14" strokeWidth={1.75} />
                <p className="text-3xl font-semibold">{current.gloss}</p>
              </div>
            )}
            {finished && (
              <button
                type="button"
                onClick={replay}
                aria-label={t.reply.replay}
                className="absolute inset-0 grid place-items-center bg-ink/60"
              >
                <span aria-hidden className="grid size-20 place-items-center rounded-full bg-signal text-on-signal">
                  <RotateCcw className="size-10" strokeWidth={2.5} />
                </span>
              </button>
            )}
          </div>

          <ol className="flex flex-wrap gap-1.5" aria-hidden>
            {signs.map((sign, i) => (
              <li
                key={`${sign.gloss_id}-${i}`}
                className={cn(
                  "rounded-md px-2 py-0.5 text-base transition-colors",
                  i === index ? "bg-signal text-on-signal" : i < index ? "bg-paper-sunk" : "text-ink-soft",
                )}
              >
                {sign.gloss}
              </li>
            ))}
          </ol>
        </>
      )}

      <p className="text-base text-ink-soft">{gloss.text_display}</p>
      {gloss.fingerspell.length > 0 && <p className="text-base">{gloss.fingerspell.join(" · ")}</p>}
      {gloss.unknown.length > 0 && <p className="text-base text-ink-soft">{gloss.unknown.join(" · ")}</p>}

      <div className="flex justify-center gap-6">
        {signs.length > 0 && (
          <>
            <IconButton icon={<RotateCcw className="size-8" />} label={t.reply.replay} onClick={replay} />
            <IconButton
              icon={slow ? <Rabbit className="size-8" /> : <Snail className="size-8" />}
              label={slow ? t.reply.normalSpeed : t.reply.slower}
              onClick={() => setSpeed(slow ? 1 : CLIPS.speeds[1])}
            />
          </>
        )}
        <IconButton icon={<X className="size-8" />} label={t.reply.close} onClick={onClose} tone="ghost" />
      </div>
    </section>
  );
}

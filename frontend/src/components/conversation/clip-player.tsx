"use client";

import { Gauge, RotateCcw, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import type { GlossResponse } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { CLIPS } from "@/lib/settings";
import { cn } from "@/lib/utils";

/**
 * Plays the reply as sign clips back to back, with each word written under the clip.
 * A clip that fails to load shows its word instead, so the reply never stalls on one missing file.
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

  return (
    <section aria-labelledby="reply-title" className="flex flex-col gap-3 [&>*]:shrink-0">
      <div className="flex items-center justify-between gap-2">
        <h3 id="reply-title" className="text-lg font-semibold">
          {t.reply.title}
        </h3>
        <Button variant="ghost" onClick={onClose} aria-label={t.reply.close} className="size-12 px-0">
          <X aria-hidden className="size-6" />
        </Button>
      </div>

      <p className="text-2xl font-medium">{gloss.text_display}</p>

      {signs.length > 0 && (
        <>
          <div className="relative aspect-video w-full overflow-hidden rounded-tile bg-ink text-paper">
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
            {(missing || finished) && (
              <div className="absolute inset-0 grid place-items-center p-4 text-center">
                {missing && current ? (
                  <div>
                    <p className="text-4xl font-semibold">{current.gloss}</p>
                    <p className="mt-2 text-sm text-paper-soft">{t.reply.clipMissing}</p>
                  </div>
                ) : (
                  <Button variant="signal" size="lg" onClick={replay}>
                    <RotateCcw aria-hidden className="size-5" />
                    {t.reply.replay}
                  </Button>
                )}
              </div>
            )}
          </div>

          <ol className="flex flex-wrap gap-2" aria-label={t.reply.title}>
            {signs.map((sign, i) => (
              <li
                key={`${sign.gloss_id}-${i}`}
                aria-current={i === index ? "step" : undefined}
                className={cn(
                  "rounded-lg px-3 py-1 text-xl transition-colors",
                  i === index ? "bg-signal text-on-signal" : i < index ? "bg-paper-sunk" : "text-ink-soft",
                )}
              >
                {sign.gloss}
              </li>
            ))}
          </ol>

          <div className="flex flex-wrap gap-2">
            <Button variant="outline" onClick={replay}>
              <RotateCcw aria-hidden className="size-5" />
              {t.reply.replay}
            </Button>
            <Button variant="outline" aria-pressed={speed !== 1} onClick={() => setSpeed(speed === 1 ? CLIPS.speeds[1] : 1)}>
              <Gauge aria-hidden className="size-5" />
              {speed === 1 ? t.reply.slower : t.reply.normalSpeed}
            </Button>
          </div>
        </>
      )}

      {gloss.fingerspell.length > 0 && <WordList label={t.reply.fingerspell} words={gloss.fingerspell} />}
      {gloss.unknown.length > 0 && <WordList label={t.reply.unknown} words={gloss.unknown} />}
    </section>
  );
}

function WordList({ label, words }: { label: string; words: string[] }) {
  return (
    <div>
      <p className="text-sm font-medium text-ink-soft">{label}</p>
      <p className="text-xl">{words.join(" · ")}</p>
    </div>
  );
}

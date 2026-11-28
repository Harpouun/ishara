"use client";

import { Mic, Square } from "lucide-react";
import { useEffect, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";
import { useT } from "@/lib/i18n/provider";
import { AUDIO } from "@/lib/settings";
import { EqualizerBars } from "@/components/motion/effects";
import { cn } from "@/lib/utils";
import type { Mic as MicState } from "./use-conversation";

/**
 * Hold to talk, or tap once to start and tap again to stop (holding is hard for some people).
 * Keyboard: Enter or Space toggles. A ring shows the 30 second limit running out.
 */
export function MicButton({
  mic,
  disabled,
  onStart,
  onStop,
}: {
  mic: MicState;
  disabled: boolean;
  onStart(): void;
  onStop(): void;
}) {
  const t = useT();
  const pressedAt = useRef<number | null>(null);
  const [tapMode, setTapMode] = useState(false);
  const recording = mic.kind === "recording";
  const processing = mic.kind === "processing";
  const starting = mic.kind === "starting";
  const secondsLeft = useCountdown(recording ? mic.startedAt : null);

  const down = (e: PointerEvent<HTMLButtonElement>) => {
    if (disabled || processing || e.button !== 0) return;
    e.currentTarget.setPointerCapture(e.pointerId);
    if (recording) {
      setTapMode(false);
      onStop();
      return;
    }
    pressedAt.current = Date.now();
    onStart();
  };

  const up = () => {
    if (pressedAt.current === null) return;
    const held = Date.now() - pressedAt.current;
    pressedAt.current = null;
    if (held < AUDIO.tapThresholdMs) setTapMode(true);
    else onStop();
  };

  const key = (e: KeyboardEvent<HTMLButtonElement>) => {
    if (e.key !== "Enter" && e.key !== " ") return;
    e.preventDefault();
    if (e.repeat || disabled || processing) return;
    if (recording) {
      setTapMode(false);
      onStop();
    } else {
      setTapMode(true);
      onStart();
    }
  };

  const label = starting ? t.hearing.micStarting : processing ? t.hearing.micProcessing : recording ? (tapMode ? t.hearing.micStop : t.hearing.micRecording) : t.hearing.micHold;
  const progress = recording && secondsLeft !== null ? secondsLeft / (AUDIO.maxDurationMs / 1000) : 1;

  return (
    <div className="flex flex-col items-center gap-2">
      <button
        type="button"
        disabled={disabled || processing || starting}
        onPointerDown={down}
        onPointerUp={up}
        onPointerCancel={up}
        onKeyDown={key}
        onContextMenu={(e) => e.preventDefault()}
        aria-pressed={recording}
        aria-label={label}
        className={cn(
          "relative grid size-24 place-items-center rounded-full bg-signal text-on-signal shadow-[0_12px_28px_-12px_rgb(215_53_31/0.85)] select-none",
          "transition-[transform,filter] duration-150 active:scale-95 disabled:opacity-45",
          recording && "live-ring scale-105",
        )}
        style={{ WebkitTouchCallout: "none" }}
      >
        {recording && (
          <svg aria-hidden viewBox="0 0 100 100" className="absolute inset-0 -rotate-90">
            <circle cx="50" cy="50" r="47" fill="none" stroke="currentColor" strokeOpacity={0.25} strokeWidth="4" />
            <circle
              cx="50"
              cy="50"
              r="47"
              fill="none"
              stroke="currentColor"
              strokeWidth="4"
              strokeLinecap="round"
              pathLength={1}
              strokeDasharray={`${progress} 1`}
              className="transition-[stroke-dasharray] duration-200 ease-linear"
            />
          </svg>
        )}
        {recording && tapMode ? <Square aria-hidden className="size-10 fill-current" /> : recording ? <EqualizerBars className="h-9 [&>span]:w-[5px]" /> : <Mic aria-hidden className="size-11" strokeWidth={2.25} />}
      </button>
      <p aria-live="polite" className="max-w-36 text-center text-2xl leading-tight font-medium">
        {label}
        {recording && secondsLeft !== null && <span className="block text-xl tabular-nums text-ink-soft">{t.hearing.secondsLeft(secondsLeft)}</span>}
      </p>
    </div>
  );
}

function useCountdown(startedAt: number | null): number | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (startedAt === null) return;
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, [startedAt]);
  if (startedAt === null) return null;
  return Math.max(0, Math.ceil((AUDIO.maxDurationMs - (now - startedAt)) / 1000));
}

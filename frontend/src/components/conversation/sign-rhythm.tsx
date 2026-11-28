"use client";

import { Check, Hand, Pause } from "lucide-react";
import { useEffect, useState } from "react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/** Sign, pause, sign, pause: the rhythm the recogniser needs to cut the video into single signs. */
const STEPS = ["sign", "pause", "sign", "pause"] as const;
/** A sign is held longer than a pause, the way the person should do it. */
const STEP_MS = { sign: 900, pause: 600 } as const;

/**
 * Shows the rhythm without words: a hand lights up (sign), then a pause mark (rest), and again.
 * `lg` is the notice before recording, `sm` the quiet reminder while recording.
 */
/** `beat` counts the signs read so far: each new one pops a check under the strip (the pause worked). */
export function SignRhythm({ size = "lg", className, beat = 0 }: { size?: "lg" | "sm"; className?: string; beat?: number }) {
  const t = useT();
  const reduce = useReducedMotion();
  const [active, setActive] = useState(0);

  useEffect(() => {
    if (reduce) return;
    const id = setTimeout(() => setActive((i) => (i + 1) % STEPS.length), STEP_MS[STEPS[active]]);
    return () => clearTimeout(id);
  }, [active, reduce]);

  const lg = size === "lg";
  return (
    <div className={cn("relative", className)}>
    <ol aria-hidden className={cn("flex items-end justify-center", lg ? "gap-3" : "gap-1.5")}>
      {STEPS.map((step, i) => {
        const on = !reduce && i === active;
        const sign = step === "sign";
        return (
          <li key={i} className="flex flex-col items-center gap-1.5">
            <span
              className={cn(
                "grid place-items-center rounded-full transition-all duration-300 ease-[var(--ease-standard)]",
                lg ? (sign ? "size-16" : "size-12") : sign ? "size-9" : "size-7",
                sign
                  ? on
                    ? "scale-110 bg-signal text-on-signal shadow-[0_8px_24px_-8px_rgb(215_53_31/0.9)]"
                    : "bg-white/15 text-white/80"
                  : on
                    ? "scale-110 bg-white text-ink"
                    : "bg-white/10 text-white/60",
              )}
            >
              {sign ? (
                <Hand className={lg ? "size-8" : "size-5"} strokeWidth={2.25} />
              ) : (
                <Pause className={lg ? "size-5" : "size-3.5"} strokeWidth={2.5} fill="currentColor" />
              )}
            </span>
            {lg && <span className={cn("text-sm font-semibold transition-colors", on ? "text-white" : "text-white/60")}>{sign ? t.signing.rhythmSign : t.signing.rhythmPause}</span>}
          </li>
        );
      })}
    </ol>
      <AnimatePresence>
        {beat > 0 && (
          <span key={beat} aria-hidden className="pointer-events-none absolute inset-x-0 top-full mt-1 flex justify-center">
            <motion.span
              initial={{ opacity: 0, y: -4, scale: 0.6 }}
              animate={{ opacity: [0, 1, 1, 0], y: [-4, 6, 6, 10], scale: [0.6, 1.1, 1, 1] }}
              transition={{ duration: 1.1, times: [0, 0.2, 0.75, 1] }}
              className="grid size-7 place-items-center rounded-full bg-[#1f9d55] text-white"
            >
              <Check className="size-4" strokeWidth={3.5} />
            </motion.span>
          </span>
        )}
      </AnimatePresence>
    </div>
  );
}

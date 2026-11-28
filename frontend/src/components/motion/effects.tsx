"use client";

import { motion, useReducedMotion } from "motion/react";
import { cn } from "@/lib/utils";

/*
  Small motion pieces from the team's effect catalogue, each tied to one meaning in Ishara.
  All of them keep the final state visible without motion (prefers-reduced-motion shows it at once).
*/

/** Same rule as every reveal in our sites: a stagger caps at 4 steps of 60 ms, later words share the last step. */
const STEP_S = 0.06;
const MAX_STEPS = 4;

/** Word Stagger + Blur In: a new translated message settles word by word, like live captions. */
export function WordReveal({ text, className, delay = 0 }: { text: string; className?: string; delay?: number }) {
  const reduce = useReducedMotion();
  if (reduce) return <span className={className}>{text}</span>;
  const words = text.split(/(\s+)/);
  let index = 0;
  return (
    <span className={className}>
      {words.map((word, i) => {
        if (/^\s+$/.test(word)) return word;
        const step = Math.min(index++, MAX_STEPS);
        return (
          <motion.span
            key={i}
            className="inline-block"
            initial={{ opacity: 0, filter: "blur(6px)", y: 6 }}
            animate={{ opacity: 1, filter: "blur(0px)", y: 0 }}
            transition={{ duration: 0.42, delay: delay + step * STEP_S, ease: [0.05, 0.7, 0.1, 1] }}
          >
            {word}
          </motion.span>
        );
      })}
    </span>
  );
}

/** Like Burst: short rays around a confirmed action, so "sent" is unmistakable without a word. */
export function Burst({ className }: { className?: string }) {
  const reduce = useReducedMotion();
  if (reduce) return null;
  return (
    <span aria-hidden className={cn("pointer-events-none absolute inset-0", className)}>
      {Array.from({ length: 10 }, (_, i) => {
        const angle = (i / 10) * Math.PI * 2;
        return (
          <motion.span
            key={i}
            className="absolute top-1/2 left-1/2 size-2.5 rounded-full bg-signal"
            initial={{ x: "-50%", y: "-50%", scale: 0.6, opacity: 1 }}
            animate={{ x: `calc(-50% + ${Math.cos(angle) * 78}px)`, y: `calc(-50% + ${Math.sin(angle) * 78}px)`, scale: 0, opacity: 0 }}
            transition={{ duration: 0.6, ease: [0.05, 0.7, 0.1, 1], delay: 0.08 }}
          />
        );
      })}
    </span>
  );
}

/** Equalizer Bars: the microphone is hearing the staff member. */
export function EqualizerBars({ className }: { className?: string }) {
  return (
    <span aria-hidden className={cn("flex h-5 items-end gap-[3px]", className)}>
      {[0, 0.2, 0.1, 0.3, 0.15].map((delay, i) => (
        <span key={i} className="eq-bar h-full w-[3px] rounded-full bg-current" style={{ animationDelay: `${delay}s` }} />
      ))}
    </span>
  );
}

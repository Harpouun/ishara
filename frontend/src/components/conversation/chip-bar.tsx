"use client";

import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import type { Recognition, RecognizedSign } from "@/lib/api/types";
import { LANG_META } from "@/lib/i18n/languages";
import { useLang, useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";
import { SignTile } from "./sign-tile";

/**
 * The recognised message as a row of sign clips, checked by the deaf person before anything is said in
 * their name. No reading needed: a doubtful sign carries a "?" badge; tapping a sign swaps the row for
 * its alternatives (same place, same size), tapping one picks it, the back arrow returns.
 */
export function ChipBar({
  recognition,
  picks,
  onPick,
  onOpenChange,
  disabled = false,
}: {
  recognition: Recognition;
  picks: Record<number, string>;
  onPick(index: number, glossId: string): void;
  /** Tells the review screen when a choice is open, so it can make room for it. */
  onOpenChange?(open: boolean): void;
  disabled?: boolean;
}) {
  const t = useT();
  const lang = useLang();
  const [open, setOpen] = useState<number | null>(null);
  // Play the recognised signs once, in order, so the message reads as a sentence; then all hold still.
  const [seq, setSeq] = useState(0);
  const advance = useCallback(() => setSeq((n) => n + 1), []);
  const openSign = recognition.signs.find((s) => s.index === open) ?? null;
  const Back = LANG_META[lang].dir === "rtl" ? ArrowRight : ArrowLeft;

  useEffect(() => {
    onOpenChange?.(open !== null);
  }, [open, onOpenChange]);

  return (
    <div className="flex flex-col gap-3">
      <AnimatePresence mode="popLayout" initial={false}>
        {openSign ? (
          <motion.div key="alts" initial={{ opacity: 0, x: 24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: 24 }} transition={{ duration: 0.2 }} className="flex flex-col gap-3">
            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={() => setOpen(null)}
                aria-label={t.reply.close}
                className="grid size-11 shrink-0 place-items-center rounded-full bg-surface shadow-card ring-1 ring-paper-line transition-transform active:scale-95"
              >
                <Back aria-hidden className="size-5" strokeWidth={2.5} />
              </button>
              <p className="text-[15px] font-medium text-ink-soft">{t.signing.alternativesFor(openSign.gloss)}</p>
            </div>
            <ul role="group" aria-label={t.signing.alternativesFor(openSign.gloss)} className="-mx-5 flex snap-x scroll-px-6 gap-3 overflow-x-auto px-6 pt-3 pb-2">
              {[{ gloss: openSign.gloss, gloss_id: openSign.gloss_id }, ...openSign.alternatives].map((option) => {
                const selected = option.gloss_id === (picks[openSign.index] ?? openSign.gloss_id);
                return (
                  <li key={option.gloss_id} className="snap-start">
                    <button
                      type="button"
                      aria-label={option.gloss}
                      aria-pressed={selected}
                      onClick={() => {
                        onPick(openSign.index, option.gloss_id);
                        setOpen(null);
                      }}
                      className="relative rounded-[24px] p-1 transition-transform duration-150 active:scale-[0.96]"
                    >
                      <SignTile glossId={option.gloss_id} gloss={option.gloss} ring={selected ? "picked" : null} />
                      {selected && <Badge kind="check" />}
                    </button>
                  </li>
                );
              })}
            </ul>
          </motion.div>
        ) : (
          <motion.ol key="signs" initial={{ opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -24 }} transition={{ duration: 0.2 }} className="-mx-5 flex snap-x scroll-px-6 gap-3 overflow-x-auto px-6 pt-3 pb-2">
            {recognition.signs.map((sign, i) => (
              <li key={sign.index} className="snap-start">
                <SignChoice
                  sign={sign}
                  pickedId={picks[sign.index] ?? sign.gloss_id}
                  disabled={disabled}
                  playing={seq === i}
                  onDone={advance}
                  onOpen={() => setOpen(sign.index)}
                />
              </li>
            ))}
          </motion.ol>
        )}
      </AnimatePresence>
    </div>
  );
}

function SignChoice({
  sign,
  pickedId,
  disabled,
  playing,
  onDone,
  onOpen,
}: {
  sign: RecognizedSign;
  pickedId: string;
  disabled: boolean;
  playing: boolean;
  onDone(): void;
  onOpen(): void;
}) {
  const t = useT();
  const options = [{ gloss: sign.gloss, gloss_id: sign.gloss_id }, ...sign.alternatives];
  const picked = options.find((o) => o.gloss_id === pickedId) ?? options[0];
  const changed = picked.gloss_id !== sign.gloss_id;
  const doubtful = sign.uncertain && !changed;
  const hasChoices = sign.alternatives.length > 0;

  return (
    <button
      type="button"
      disabled={disabled || !hasChoices}
      aria-haspopup={hasChoices ? "true" : undefined}
      aria-label={`${picked.gloss}${doubtful ? `. ${t.signing.uncertain}` : ""}`}
      onClick={onOpen}
      className="relative rounded-[24px] p-1 transition-transform duration-150 active:scale-[0.96] disabled:active:scale-100"
    >
      <SignTile glossId={picked.gloss_id} gloss={picked.gloss} playing={playing} onDone={onDone} ring={doubtful ? "doubt" : changed ? "picked" : null} />
      {doubtful && <Badge kind="doubt" />}
      {changed && <Badge kind="check" />}
    </button>
  );
}

/** Corner badges carry meaning by shape, not words: "?" for a doubtful sign, a check for a chosen one. */
function Badge({ kind }: { kind: "doubt" | "check" }) {
  return (
    <motion.span
      aria-hidden
      // The doubt badge pulses once when the signs appear, so the eye finds the sign to check.
      initial={{ scale: kind === "doubt" ? 1 : 0.6, opacity: kind === "doubt" ? 1 : 0 }}
      animate={kind === "doubt" ? { scale: [1, 1.18, 1] } : { scale: 1, opacity: 1 }}
      transition={kind === "doubt" ? { duration: 0.45, delay: 0.35 } : { type: "spring", stiffness: 520, damping: 26 }}
      className={cn(
        "absolute -end-0.5 -top-0.5 grid size-8 place-items-center rounded-full border-[3px] border-paper text-base font-black",
        kind === "doubt" ? "bg-ink text-paper" : "bg-signal text-on-signal",
      )}
    >
      {kind === "doubt" ? "?" : <Check className="size-4.5" strokeWidth={3.5} />}
    </motion.span>
  );
}

/** Signs seen so far while the person is still recording: read-only, quiet, in arrival order. */
export function PartialChips({ signs }: { signs: RecognizedSign[] }) {
  return (
    <ol className="flex max-w-full flex-wrap justify-center gap-2" aria-hidden>
      <AnimatePresence initial={false}>
        {signs.map((sign, i) => (
          <motion.li key={`${i}-${sign.gloss_id}`} initial={{ opacity: 0, scale: 0.9, y: 6 }} animate={{ opacity: 1, scale: 1, y: 0 }} transition={{ type: "spring", stiffness: 420, damping: 30 }}>
            <SignTile glossId={sign.gloss_id} gloss={sign.gloss} size="sm" className="text-white [text-shadow:0_1px_6px_rgb(0_0_0/0.7)]" />
          </motion.li>
        ))}
      </AnimatePresence>
    </ol>
  );
}

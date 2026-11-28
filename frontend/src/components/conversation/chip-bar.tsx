"use client";

import { Check, ChevronDown } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useId, useRef, useState } from "react";
import type { Recognition, RecognizedSign } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";

/**
 * Recognised signs as chips the deaf person checks before anything is said in their name.
 * Uncertain chips are dashed and labelled in words. Tapping a chip opens its alternatives in a panel
 * below the chips, in the page flow, so on small screens it can never cover Send or be clipped.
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
  /** Tells the review screen when a choice is open, so it can make room for it on small screens. */
  onOpenChange?(open: boolean): void;
  disabled?: boolean;
}) {
  const t = useT();
  const panelId = useId();
  const [open, setOpen] = useState<number | null>(null);
  const openSign = recognition.signs.find((s) => s.index === open) ?? null;
  const barRef = useRef<HTMLDivElement>(null);

  // On a phone the panel can open below the visible area. Scroll the chips to the top of the panel's
  // scroll area, so the word being corrected and its choices are seen together.
  useEffect(() => {
    onOpenChange?.(open !== null);
    if (open === null) return;
    const id = setTimeout(() => barRef.current?.scrollIntoView({ block: "start", behavior: "smooth" }), 200);
    return () => clearTimeout(id);
  }, [open, onOpenChange]);

  return (
    <div ref={barRef} className="flex scroll-mt-4 flex-col gap-3">
      <ol className="flex flex-wrap gap-2">
        {recognition.signs.map((sign) => (
          <li key={sign.index}>
            <Chip
              sign={sign}
              pickedId={picks[sign.index] ?? sign.gloss_id}
              open={open === sign.index}
              disabled={disabled}
              panelId={panelId}
              onToggle={() => setOpen((current) => (current === sign.index ? null : sign.index))}
            />
          </li>
        ))}
      </ol>

      <AnimatePresence initial={false}>
        {openSign && (
          <motion.div
            key={openSign.index}
            id={panelId}
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <div className="rounded-tile border-2 border-ink bg-paper p-2">
              <p className="px-2 pb-1 text-base text-ink-soft">{t.signing.alternativesFor(openSign.gloss)}</p>
              <ul className="flex flex-col gap-1">
                {[{ gloss: openSign.gloss, gloss_id: openSign.gloss_id }, ...openSign.alternatives].map((option, i) => {
                  const selected = option.gloss_id === (picks[openSign.index] ?? openSign.gloss_id);
                  return (
                    <li key={option.gloss_id}>
                      <button
                        type="button"
                        onClick={() => {
                          onPick(openSign.index, option.gloss_id);
                          setOpen(null);
                        }}
                        aria-current={selected ? "true" : undefined}
                        className={cn(
                          "flex min-h-12 w-full items-center gap-3 rounded-lg px-3 text-start text-xl transition-colors",
                          selected ? "bg-ink text-paper" : "hover:bg-paper-sunk",
                        )}
                      >
                        <span className="flex-1">{option.gloss}</span>
                        {i === 0 && <span className="text-sm opacity-75">{t.signing.keep}</span>}
                        {selected && <Check aria-hidden className="size-5" />}
                      </button>
                    </li>
                  );
                })}
              </ul>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function Chip({
  sign,
  pickedId,
  open,
  disabled,
  panelId,
  onToggle,
}: {
  sign: RecognizedSign;
  pickedId: string;
  open: boolean;
  disabled: boolean;
  panelId: string;
  onToggle(): void;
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
      aria-expanded={hasChoices ? open : undefined}
      aria-controls={hasChoices && open ? panelId : undefined}
      aria-label={hasChoices ? `${picked.gloss}. ${doubtful ? t.signing.uncertain + ". " : ""}${t.signing.alternativesFor(picked.gloss)}` : picked.gloss}
      onClick={onToggle}
      className={cn(
        "flex min-h-14 items-center gap-2 rounded-tile border-2 bg-paper px-4 text-2xl font-medium",
        "transition-[transform,background-color,border-color] duration-150 active:scale-[0.97] disabled:cursor-default disabled:active:scale-100",
        doubtful ? "border-dashed border-ink" : "border-ink",
        changed && "border-solid bg-ink text-paper",
        open && "ring-3 ring-ink ring-offset-2 ring-offset-paper",
      )}
    >
      <span>{picked.gloss}</span>
      {doubtful && <span className="rounded-full bg-paper-sunk px-2 py-0.5 text-sm font-medium text-ink">{t.signing.uncertain}</span>}
      {hasChoices && <ChevronDown aria-hidden className={cn("size-5 transition-transform", open && "rotate-180")} />}
    </button>
  );
}

/** Signs seen so far while the person is still signing: read-only, quiet, in arrival order. */
export function PartialChips({ recognition }: { recognition: Recognition }) {
  return (
    <ol className="flex flex-wrap gap-2" aria-hidden>
      <AnimatePresence initial={false}>
        {recognition.signs.map((sign) => (
          <motion.li
            key={sign.index}
            initial={{ opacity: 0, scale: 0.9 }}
            animate={{ opacity: 0.7, scale: 1 }}
            transition={{ duration: 0.2 }}
            className="flex min-h-12 items-center rounded-tile border-2 border-dashed border-paper-edge px-3 text-xl"
          >
            {sign.gloss}
          </motion.li>
        ))}
      </AnimatePresence>
    </ol>
  );
}

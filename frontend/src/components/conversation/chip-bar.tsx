"use client";

import { Check, CircleHelp } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useId, useRef, useState } from "react";
import type { Recognition, RecognizedSign } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { cn } from "@/lib/utils";
import { SignTile } from "./sign-tile";

/**
 * The recognised message as a row of sign clips, checked by the deaf person before anything is said in
 * their name. No reading needed: a doubtful sign carries a "?" badge, tapping a sign opens the other
 * possible signs as clips, and tapping one of those picks it.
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

  // Scroll the signs to the top of the scroll area, so the sign being changed and its options show together.
  useEffect(() => {
    onOpenChange?.(open !== null);
    if (open === null) return;
    const id = setTimeout(() => barRef.current?.scrollIntoView({ block: "start", behavior: "smooth" }), 200);
    return () => clearTimeout(id);
  }, [open, onOpenChange]);

  return (
    <div ref={barRef} className="flex scroll-mt-4 flex-col gap-3">
      <ol className="flex flex-wrap gap-2.5">
        {recognition.signs.map((sign) => (
          <li key={sign.index}>
            <SignChoice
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
            role="group"
            aria-label={t.signing.alternativesFor(openSign.gloss)}
            initial={{ opacity: 0, height: 0 }}
            animate={{ opacity: 1, height: "auto" }}
            exit={{ opacity: 0, height: 0 }}
            transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
            className="overflow-hidden"
          >
            <ul className="flex flex-wrap gap-3 rounded-tile border-[3px] border-ink bg-paper-sunk p-3">
              {[{ gloss: openSign.gloss, gloss_id: openSign.gloss_id }, ...openSign.alternatives].map((option) => {
                const selected = option.gloss_id === (picks[openSign.index] ?? openSign.gloss_id);
                return (
                  <li key={option.gloss_id}>
                    <button
                      type="button"
                      aria-label={option.gloss}
                      aria-pressed={selected}
                      onClick={() => {
                        onPick(openSign.index, option.gloss_id);
                        setOpen(null);
                      }}
                      className={cn(
                        "relative rounded-2xl border-[3px] p-1.5 transition-[transform,border-color] duration-150 active:scale-[0.96]",
                        selected ? "border-ink" : "border-transparent",
                      )}
                    >
                      <SignTile glossId={option.gloss_id} gloss={option.gloss} size="lg" />
                      {selected && <Badge kind="check" />}
                    </button>
                  </li>
                );
              })}
            </ul>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function SignChoice({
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
      aria-label={`${picked.gloss}${doubtful ? `. ${t.signing.uncertain}` : ""}`}
      onClick={onToggle}
      className={cn(
        "relative rounded-2xl border-[3px] p-1.5 transition-[transform,border-color] duration-150 active:scale-[0.96] disabled:active:scale-100",
        doubtful ? "border-dashed border-ink" : changed ? "border-ink" : "border-transparent",
        open && "outline-3 outline-offset-2 outline-ink",
      )}
    >
      <SignTile glossId={picked.gloss_id} gloss={picked.gloss} />
      {doubtful && <Badge kind="doubt" />}
      {changed && <Badge kind="check" />}
    </button>
  );
}

/** Corner badges carry meaning by shape, not words: "?" for a doubtful sign, a check for a chosen one. */
function Badge({ kind }: { kind: "doubt" | "check" }) {
  const Icon = kind === "doubt" ? CircleHelp : Check;
  return (
    <span
      aria-hidden
      className={cn(
        "absolute -end-2 -top-2 grid size-9 place-items-center rounded-full border-[3px] border-paper",
        kind === "doubt" ? "bg-ink text-paper" : "bg-signal text-on-signal",
      )}
    >
      <Icon className="size-5" strokeWidth={3} />
    </span>
  );
}

/** Signs seen so far while the person is still signing: read-only, quiet, in arrival order. */
export function PartialChips({ recognition }: { recognition: Recognition }) {
  return (
    <ol className="flex flex-wrap gap-2" aria-hidden>
      <AnimatePresence initial={false}>
        {recognition.signs.map((sign) => (
          <motion.li key={sign.index} initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 0.75, scale: 1 }} transition={{ duration: 0.2 }}>
            <SignTile glossId={sign.gloss_id} gloss={sign.gloss} />
          </motion.li>
        ))}
      </AnimatePresence>
    </ol>
  );
}

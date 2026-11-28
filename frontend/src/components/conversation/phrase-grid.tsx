"use client";

import { RotateCcw, X } from "lucide-react";
import { useEffect, useRef } from "react";
import { NamedIcon } from "@/components/ui/icon";
import { IconButton } from "@/components/ui/icon-button";
import { Notice } from "@/components/ui/notice";
import type { Phrase } from "@/lib/api/types";
import { useLang, useT } from "@/lib/i18n/provider";
import type { Phrases } from "./use-conversation";

/**
 * The fallback that always works: ready-made sentences, kept in memory and cached for offline use.
 * Each one is a large pictogram first, so it can be chosen without reading; the sentence is a caption.
 */
export function PhraseGrid({
  phrases,
  onPick,
  onClose,
  onRetry,
}: {
  phrases: Phrases;
  onPick(phrase: Phrase): void;
  onClose(): void;
  onRetry(): void;
}) {
  const t = useT();
  const lang = useLang();
  const firstRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    firstRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose, phrases.kind]);

  return (
    <section aria-label={t.phrases.title} className="flex flex-col gap-4">
      {phrases.kind === "failed" && (
        <Notice kind="alert">{t.phrases.failed}</Notice>
      )}
      {phrases.kind === "ready" && phrases.phrases.length === 0 && <Notice>{t.phrases.empty}</Notice>}
      {phrases.kind === "ready" && (
        // One grouped list, like an iOS inset table: any number of phrases, no orphan cells.
        <ul className="divide-y divide-paper-line overflow-hidden rounded-tile bg-surface shadow-card ring-1 ring-paper-line">
          {phrases.phrases.map((phrase, i) => (
            <li key={phrase.id}>
              <button
                ref={i === 0 ? firstRef : undefined}
                type="button"
                onClick={() => onPick(phrase)}
                className="flex min-h-[72px] w-full items-center gap-4 px-4 py-3 text-start transition-colors duration-150 active:bg-paper-sunk"
              >
                <span aria-hidden className="grid size-12 shrink-0 place-items-center rounded-2xl bg-ink text-paper">
                  <NamedIcon name={phrase.icon} className="size-6" />
                </span>
                <span className="text-[19px] leading-snug font-semibold">{phrase[lang]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
      <div className="flex justify-center gap-8">
        {phrases.kind === "failed" && <IconButton icon={<RotateCcw className="size-8" />} label={t.start.retry} onClick={onRetry} />}
        <IconButton icon={<X className="size-8" />} label={t.phrases.close} onClick={onClose} />
      </div>
    </section>
  );
}

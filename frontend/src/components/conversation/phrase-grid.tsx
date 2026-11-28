"use client";

import { X } from "lucide-react";
import { useEffect, useRef } from "react";
import { Button } from "@/components/ui/button";
import { NamedIcon } from "@/components/ui/icon";
import { Notice } from "@/components/ui/notice";
import type { Phrase } from "@/lib/api/types";
import { useLang, useT } from "@/lib/i18n/provider";
import type { Phrases } from "./use-conversation";

/** The fallback that always works: ready-made sentences, kept in memory and cached for offline use. */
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
  const headingRef = useRef<HTMLHeadingElement>(null);

  useEffect(() => {
    headingRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <section aria-labelledby="phrases-title" className="flex min-h-0 flex-col gap-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 id="phrases-title" ref={headingRef} tabIndex={-1} className="text-xl font-semibold outline-none">
            {t.phrases.title}
          </h3>
          <p className="text-base text-ink-soft">{t.phrases.hint}</p>
        </div>
        <Button variant="ghost" onClick={onClose} aria-label={t.phrases.close} className="size-12 shrink-0 px-0">
          <X aria-hidden className="size-6" />
        </Button>
      </div>

      {phrases.kind === "failed" && (
        <Notice
          kind="alert"
          action={
            <Button variant="outline" onClick={onRetry}>
              {t.start.retry}
            </Button>
          }
        >
          {t.phrases.failed}
        </Notice>
      )}
      {phrases.kind === "ready" && phrases.phrases.length === 0 && <Notice>{t.phrases.empty}</Notice>}
      {phrases.kind === "ready" && (
        <ul className="grid gap-2 overflow-y-auto sm:grid-cols-2">
          {phrases.phrases.map((phrase) => (
            <li key={phrase.id}>
              <button
                type="button"
                onClick={() => onPick(phrase)}
                className="flex min-h-16 w-full items-center gap-3 rounded-tile border-2 border-ink bg-paper px-4 py-3 text-start text-xl font-medium transition-[transform,background-color] duration-150 hover:bg-paper-sunk active:scale-[0.98]"
              >
                <NamedIcon name={phrase.icon} className="size-7 shrink-0" />
                <span>{phrase[lang]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

"use client";

import { MOCK_MODE } from "@/lib/settings";
import { useT } from "@/lib/i18n/provider";

/** Wordmark in both scripts: the product is named the same way at every counter. */
export function Wordmark({ className }: { className?: string }) {
  return (
    <span className={className}>
      <span lang="ar" className="font-semibold">
        إشارة
      </span>
      <span aria-hidden className="mx-2 opacity-40">
        ·
      </span>
      <span lang="en" className="font-semibold tracking-tight">
        Ishara
      </span>
    </span>
  );
}

export function DemoBadge() {
  const t = useT();
  if (!MOCK_MODE) return null;
  return (
    <span className="inline-flex min-h-7 shrink-0 items-center rounded-full bg-paper-sunk px-2.5 text-xs font-semibold whitespace-nowrap text-ink-soft">
      {t.demoBadge}
    </span>
  );
}

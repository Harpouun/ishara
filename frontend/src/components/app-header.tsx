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
    <span className="inline-flex min-h-8 items-center rounded-full border-2 border-current px-3 text-sm font-medium whitespace-nowrap">
      {t.demoBadge}
    </span>
  );
}

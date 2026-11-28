"use client";

import Link from "next/link";
import { Wordmark } from "@/components/app-header";
import { SignerDots } from "@/components/signer-dots";
import { LangScope, useT } from "@/lib/i18n/provider";
import { useAppState } from "@/lib/state/app-state";

export default function NotFound() {
  const { uiLang } = useAppState();
  return (
    <LangScope lang={uiLang} as="main" className="grain grid min-h-dvh place-items-center px-6">
      <Content />
    </LangScope>
  );
}

function Content() {
  const t = useT();
  return (
    <div className="flex max-w-md flex-col items-center gap-6 text-center">
      <SignerDots still className="w-28 opacity-80" />
      <Wordmark className="text-lg" />
      <h1 className="text-display font-semibold">{t.notFound.title}</h1>
      <Link
        href="/"
        className="inline-flex min-h-14 items-center rounded-full bg-ink px-6 text-lg font-medium text-paper hover:bg-ink-raised"
      >
        {t.notFound.back}
      </Link>
    </div>
  );
}

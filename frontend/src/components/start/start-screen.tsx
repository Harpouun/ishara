"use client";

import { ArrowLeft, ArrowRight, Check, Lock, MessageSquareText } from "lucide-react";
import { useRouter } from "next/navigation";
import { AnimatePresence, motion } from "motion/react";
import { useCallback, useEffect, useState } from "react";
import { DemoBadge, Wordmark } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { PlaceIcon } from "@/components/ui/place-icon";
import { Segmented } from "@/components/ui/segmented";
import { api, asApiError, type ApiError, type Context, type ContextId, type OutputLang } from "@/lib/api";
import { LANG_META, LANGS, type Lang } from "@/lib/i18n/languages";
import { LangScope, useLang, useT } from "@/lib/i18n/provider";
import { CONFIG_MISSING, TIMING } from "@/lib/settings";
import { useAppState } from "@/lib/state/app-state";
import { useOnline } from "@/lib/use-online";
import { cn } from "@/lib/utils";

type Load = { kind: "loading" } | { kind: "ready"; contexts: Context[] } | { kind: "failed"; error: ApiError };

const languageOptions = LANGS.map((lang) => ({ value: lang, label: LANG_META[lang].name, lang: LANG_META[lang].htmlLang }));

export function StartScreen() {
  const { uiLang, setUiLang } = useAppState();
  return (
    <LangScope lang={uiLang} as="main" className="min-h-dvh">
      <Start uiLang={uiLang} setUiLang={setUiLang} />
    </LangScope>
  );
}

function Start({ uiLang, setUiLang }: { uiLang: Lang; setUiLang(lang: Lang): void }) {
  const t = useT();
  const lang = useLang();
  const router = useRouter();
  const online = useOnline();
  const { setConversation } = useAppState();

  const [load, setLoad] = useState<Load>({ kind: "loading" });
  const [showSkeleton, setShowSkeleton] = useState(false);
  const [attempt, setAttempt] = useState(0);
  const [contextId, setContextId] = useState<ContextId | null>(null);
  const [outputLang, setOutputLang] = useState<OutputLang>("darija");
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<ApiError | null>(null);

  useEffect(() => {
    if (CONFIG_MISSING) return;
    let live = true;
    api
      .contexts()
      .then((contexts) => {
        if (!live) return;
        setLoad({ kind: "ready", contexts });
        setContextId((current) => current ?? contexts[0]?.id ?? null);
      })
      .catch((error: unknown) => live && setLoad({ kind: "failed", error: asApiError(error) }));
    return () => {
      live = false;
    };
  }, [attempt]);

  // The skeleton only appears when loading is slow, so fast answers never flicker.
  useEffect(() => {
    if (load.kind !== "loading") return;
    const id = setTimeout(() => setShowSkeleton(true), TIMING.loadingDelayMs);
    return () => clearTimeout(id);
  }, [load.kind]);

  const retry = useCallback(() => {
    setShowSkeleton(false);
    setLoad({ kind: "loading" });
    setAttempt((n) => n + 1);
  }, []);

  const contexts = load.kind === "ready" ? load.contexts : [];
  const chosen = contexts.find((c) => c.id === contextId) ?? null;

  async function begin() {
    if (!chosen) return;
    setStarting(true);
    setStartError(null);
    try {
      const session = await api.createSession(chosen.id, outputLang);
      // Warm the phrase cache now, so the offline fallback has data before it is ever needed.
      api.phrases(chosen.id).catch(() => undefined);
      setConversation({ context: chosen, outputLang, session });
      router.push("/conversation/");
    } catch (error) {
      setStartError(asApiError(error));
      setStarting(false);
    }
  }

  const Arrow = LANG_META[lang].dir === "rtl" ? ArrowLeft : ArrowRight;

  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex flex-col gap-4 px-5 pt-[max(1.25rem,env(safe-area-inset-top))]">
        <div className="flex items-center justify-between gap-3">
          <span className="flex min-w-0 items-center gap-2.5">
            {/* eslint-disable-next-line @next/next/no-img-element -- static export, the app icon is a local SVG */}
            <img src="/icon.svg" alt="" width={36} height={36} className="size-9 rounded-[10px]" />
            <Wordmark className="shrink-0 text-lg" />
          </span>
          <DemoBadge />
        </div>
        <Segmented<Lang> legend={t.start.uiLanguage} hideLegend value={uiLang} options={languageOptions} onChange={setUiLang} />
      </header>

      <div className="flex flex-1 flex-col gap-7 px-5 pt-7 pb-6">
        <h1 className="text-hero font-bold tracking-tight">{t.start.title}</h1>

        {CONFIG_MISSING && <Notice kind="alert">{t.configMissing}</Notice>}
        {!online && <Notice kind="offline">{t.offline}</Notice>}

        <fieldset className="min-w-0">
          <legend className="sr-only">{t.start.contextLabel}</legend>
          {load.kind === "failed" ? (
            <Notice
              kind="alert"
              action={
                <Button variant="outline" onClick={retry}>
                  {t.start.retry}
                </Button>
              }
            >
              <p>{t.start.contextsFailed}</p>
              <p className="text-ink-soft">{t.errors[load.error.code]}</p>
            </Notice>
          ) : load.kind === "loading" ? (
            <PlaceSkeleton visible={showSkeleton} />
          ) : (
            <div className="grid grid-cols-2 gap-3">
              {contexts.map((context, i) => (
                <PlaceTile
                  key={context.id}
                  context={context}
                  label={context.label[lang]}
                  checked={context.id === contextId}
                  // An odd last tile spans the row, so no place looks smaller than the others.
                  wide={contexts.length % 2 === 1 && i === contexts.length - 1}
                  onSelect={() => setContextId(context.id)}
                />
              ))}
            </div>
          )}
        </fieldset>

        <section className="flex flex-col gap-3 rounded-tile bg-surface p-4 shadow-card">
          <p className="flex items-center gap-2.5 text-base font-semibold">
            <span aria-hidden className="grid size-8 place-items-center rounded-full bg-paper-sunk">
              <MessageSquareText className="size-4.5" strokeWidth={2.25} />
            </span>
            {t.start.outputLabel}
          </p>
          <Segmented<OutputLang> legend={t.start.outputLabel} hideLegend value={outputLang} options={languageOptions} onChange={setOutputLang} />
        </section>

        <div className="flex flex-col gap-2 px-1 text-sm text-ink-soft">
          <p className="flex items-start gap-2">
            <Lock aria-hidden className="mt-0.5 size-4 shrink-0" strokeWidth={2.25} />
            {t.start.privacy}
          </p>
          <p>{t.start.limits}</p>
          <p className="text-xs" dir="ltr" lang="en">
            {t.start.credits}
          </p>
        </div>
      </div>

      {/* Pinned so the action is always reachable with one thumb. */}
      <div className="sticky bottom-0 z-10 flex flex-col gap-3 border-t border-paper-line/70 bg-paper/85 px-5 pt-3 pb-[max(1rem,env(safe-area-inset-bottom))] backdrop-blur-xl">
        {startError && (
          <Notice kind="alert">
            <p>{t.errors[startError.code]}</p>
            {startError.requestId && <p className="text-sm text-ink-soft">{t.errors.requestId(startError.requestId)}</p>}
          </Notice>
        )}
        <Button variant="signal" size="xl" className="w-full rounded-2xl font-bold whitespace-nowrap shadow-[0_12px_28px_-14px_rgb(215_53_31/0.9)]" disabled={!chosen || starting || CONFIG_MISSING} onClick={begin}>
          {starting ? t.start.beginning : t.start.begin}
          <Arrow aria-hidden className="size-7" strokeWidth={2.5} />
        </Button>
      </div>
    </div>
  );
}

function PlaceTile({
  context,
  label,
  checked,
  wide,
  onSelect,
}: {
  context: Context;
  label: string;
  checked: boolean;
  wide: boolean;
  onSelect(): void;
}) {
  return (
    <label
      className={cn(
        "relative flex cursor-pointer items-center gap-3 rounded-tile bg-surface p-4 shadow-card",
        "transition-[transform,box-shadow] duration-150 ease-out active:scale-[0.97]",
        "has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-(--focus)",
        wide ? "col-span-2 min-h-28 flex-row" : "min-h-40 flex-col justify-center text-center",
        checked ? "ring-[3px] ring-signal" : "ring-1 ring-paper-line",
      )}
    >
      <input type="radio" name="context" className="sr-only" value={context.id} checked={checked} onChange={onSelect} />
      <PlaceIcon name={context.icon} className={wide ? "size-16" : "size-20"} />
      <span className="text-lg font-semibold">{label}</span>
      <AnimatePresence>
        {checked && (
          <motion.span
            aria-hidden
            initial={{ scale: 0.6, opacity: 0 }}
            animate={{ scale: 1, opacity: 1 }}
            exit={{ scale: 0.6, opacity: 0 }}
            transition={{ type: "spring", stiffness: 520, damping: 26 }}
            className="absolute end-2.5 top-2.5 grid size-8 place-items-center rounded-full bg-signal text-on-signal"
          >
            <Check className="size-5" strokeWidth={3} />
          </motion.span>
        )}
      </AnimatePresence>
    </label>
  );
}

function PlaceSkeleton({ visible }: { visible: boolean }) {
  return (
    <div className={cn("grid grid-cols-2 gap-3 transition-opacity", visible ? "opacity-100" : "opacity-0")} aria-hidden>
      {Array.from({ length: 4 }, (_, i) => (
        <div key={i} className="min-h-40 animate-pulse rounded-tile bg-surface shadow-card" />
      ))}
    </div>
  );
}

"use client";

import { ArrowLeft, ArrowRight, Check, Lock, MessageSquareText } from "lucide-react";
import { useRouter } from "next/navigation";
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
    <LangScope lang={uiLang} as="main" className="grain min-h-dvh">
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
      <header className="flex flex-col gap-3 px-5 pt-5">
        <div className="flex items-center justify-between gap-3">
          <Wordmark className="text-lg" />
          <DemoBadge />
        </div>
        <Segmented<Lang> legend={t.start.uiLanguage} hideLegend value={uiLang} options={languageOptions} onChange={setUiLang} />
      </header>

      <div className="flex flex-1 flex-col gap-6 px-5 pt-6 pb-4">
        <h1 className="text-display font-semibold">{t.start.title}</h1>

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

        <div className="flex flex-col gap-2">
          <p className="flex items-center gap-2 text-base font-medium">
            <MessageSquareText aria-hidden className="size-5" />
            {t.start.outputLabel}
          </p>
          <Segmented<OutputLang> legend={t.start.outputLabel} hideLegend value={outputLang} options={languageOptions} onChange={setOutputLang} />
        </div>

        <p className="flex items-start gap-2 text-base text-ink-soft">
          <Lock aria-hidden className="mt-1 size-4 shrink-0" strokeWidth={2.25} />
          {t.start.privacy}
        </p>
        <p className="text-base text-ink-soft">{t.start.limits}</p>
        <p className="text-xs text-ink-soft" dir="ltr" lang="en">
          {t.start.credits}
        </p>
      </div>

      {/* Pinned so the action is always reachable with one thumb. */}
      <div className="texture-paper sticky bottom-0 z-10 flex flex-col gap-3 border-t border-paper-line px-5 pt-4 pb-[max(1rem,env(safe-area-inset-bottom))]">
        {startError && (
          <Notice kind="alert">
            <p>{t.errors[startError.code]}</p>
            {startError.requestId && <p className="text-sm text-ink-soft">{t.errors.requestId(startError.requestId)}</p>}
          </Notice>
        )}
        <Button variant="signal" size="xl" className="w-full whitespace-nowrap" disabled={!chosen || starting || CONFIG_MISSING} onClick={begin}>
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
        "relative flex cursor-pointer items-center gap-3 rounded-tile border-[3px] bg-paper p-4",
        "transition-[transform,border-color,background-color] duration-150 active:scale-[0.98]",
        "has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-(--focus)",
        wide ? "col-span-2 min-h-28 flex-row" : "min-h-40 flex-col justify-center text-center",
        checked ? "border-ink bg-paper-sunk" : "border-paper-edge hover:border-ink",
      )}
    >
      <input type="radio" name="context" className="sr-only" value={context.id} checked={checked} onChange={onSelect} />
      <PlaceIcon name={context.icon} className={wide ? "size-20" : "size-24"} />
      <span className="text-xl font-semibold">{label}</span>
      {checked && (
        <span aria-hidden className="absolute end-2 top-2 grid size-9 place-items-center rounded-full bg-signal text-on-signal">
          <Check className="size-6" strokeWidth={3} />
        </span>
      )}
    </label>
  );
}

function PlaceSkeleton({ visible }: { visible: boolean }) {
  return (
    <div className={cn("grid grid-cols-2 gap-3 transition-opacity", visible ? "opacity-100" : "opacity-0")} aria-hidden>
      {Array.from({ length: 4 }, (_, i) => (
        <div key={i} className="min-h-40 animate-pulse rounded-tile bg-paper-sunk" />
      ))}
    </div>
  );
}

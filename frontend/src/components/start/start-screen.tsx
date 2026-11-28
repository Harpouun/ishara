"use client";

import { ArrowLeft, ArrowRight, Lock } from "lucide-react";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { DemoBadge, Wordmark } from "@/components/app-header";
import { SignerDots } from "@/components/signer-dots";
import { Button } from "@/components/ui/button";
import { NamedIcon } from "@/components/ui/icon";
import { Notice } from "@/components/ui/notice";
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
  const [contextId, setContextId] = useState<ContextId | null>(null);
  const [outputLang, setOutputLang] = useState<OutputLang>("darija");
  const [starting, setStarting] = useState(false);
  const [startError, setStartError] = useState<ApiError | null>(null);

  const [attempt, setAttempt] = useState(0);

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

  const fetchContexts = useCallback(() => {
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
    <div className="mx-auto grid min-h-dvh max-w-6xl grid-rows-[auto_1fr_auto] gap-y-8 px-5 py-5 sm:px-8 lg:gap-y-12 lg:py-8">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <Wordmark className="text-xl" />
          <DemoBadge />
        </div>
        <div className="w-full sm:w-auto sm:min-w-96">
          <Segmented<Lang> legend={t.start.uiLanguage} hideLegend value={uiLang} options={languageOptions} onChange={setUiLang} />
        </div>
      </header>

      <div className="grid items-start gap-10 lg:grid-cols-[minmax(0,1fr)_minmax(0,22rem)] lg:gap-16">
        <div className="flex min-w-0 flex-col gap-8">
          <div className="flex flex-col gap-4">
            <SignerDots className="h-28 w-auto self-start sm:h-40 lg:hidden" />
            <div className="max-w-2xl">
              <h1 className="text-hero font-semibold tracking-tight">{t.start.title}</h1>
              <p className="mt-4 max-w-[60ch] text-xl text-ink-soft">{t.start.lead}</p>
            </div>
          </div>

          {CONFIG_MISSING && <Notice kind="alert">{t.configMissing}</Notice>}
          {!online && <Notice kind="offline">{t.offline}</Notice>}

          <fieldset className="min-w-0">
            <legend className="mb-3 text-lg font-medium">{t.start.contextLabel}</legend>
            {load.kind === "failed" ? (
              <Notice
                kind="alert"
                action={
                  <Button variant="outline" onClick={fetchContexts}>
                    {t.start.retry}
                  </Button>
                }
              >
                <p>{t.start.contextsFailed}</p>
                <p className="text-ink-soft">{t.errors[load.error.code]}</p>
              </Notice>
            ) : load.kind === "loading" ? (
              <ContextSkeleton visible={showSkeleton} />
            ) : (
              <div className="grid gap-2 sm:grid-cols-2">
                {contexts.map((context) => (
                  <ContextTile
                    key={context.id}
                    context={context}
                    label={context.label[lang]}
                    checked={context.id === contextId}
                    onSelect={() => setContextId(context.id)}
                  />
                ))}
              </div>
            )}
          </fieldset>

          <div className="max-w-xl">
            <Segmented<OutputLang> legend={t.start.outputLabel} value={outputLang} options={languageOptions} onChange={setOutputLang} />
            <p className="mt-2 text-base text-ink-soft">{t.start.outputHint}</p>
          </div>

          {/* Pinned on phones so the action is always reachable without scrolling past every option. */}
          <div className="texture-paper sticky bottom-0 z-10 -mx-5 flex flex-col gap-3 border-t border-paper-line px-5 pt-4 pb-4 sm:static sm:mx-0 sm:border-0 sm:bg-none sm:p-0">
            <Button
              variant="signal"
              size="xl"
              className="w-full text-lg whitespace-nowrap sm:w-auto sm:self-start sm:text-xl"
              disabled={!chosen || starting || CONFIG_MISSING}
              onClick={begin}
              aria-describedby="privacy-line"
            >
              {starting ? t.start.beginning : t.start.begin}
              <Arrow aria-hidden className="size-6" strokeWidth={2.25} />
            </Button>
            {startError && (
              <Notice kind="alert">
                <p>{t.errors[startError.code]}</p>
                {startError.requestId && <p className="text-sm text-ink-soft">{t.errors.requestId(startError.requestId)}</p>}
              </Notice>
            )}
          </div>
        </div>

        <aside className="hidden lg:block" aria-hidden>
          <SignerDots className="w-full" />
        </aside>
      </div>

      <footer className="grid gap-3 border-t-2 border-paper-line pt-5 text-base text-ink-soft sm:grid-cols-2 sm:gap-8">
        <p id="privacy-line" className="flex items-start gap-2 text-ink">
          <Lock aria-hidden className="mt-1 size-4 shrink-0" strokeWidth={2.25} />
          {t.start.privacy}
        </p>
        <div className="flex flex-col gap-2">
          <p>{t.start.limits}</p>
          <p className="text-sm" dir="ltr" lang="en">
            {t.start.credits}
          </p>
        </div>
      </footer>
    </div>
  );
}

function ContextTile({
  context,
  label,
  checked,
  onSelect,
}: {
  context: Context;
  label: string;
  checked: boolean;
  onSelect(): void;
}) {
  return (
    <label
      className={cn(
        "group flex min-h-16 cursor-pointer items-center gap-4 rounded-tile border-2 px-4 py-3 text-xl font-medium",
        "transition-[background-color,border-color,transform] duration-150 active:scale-[0.99]",
        "has-[:focus-visible]:outline-3 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-(--focus)",
        checked ? "border-ink bg-ink text-paper" : "border-paper-edge bg-paper hover:border-ink",
      )}
    >
      <input type="radio" name="context" className="sr-only" value={context.id} checked={checked} onChange={onSelect} />
      <NamedIcon name={context.icon} className="size-7 shrink-0" />
      <span className="min-w-0 flex-1">{label}</span>
      <span
        aria-hidden
        className={cn(
          "size-4 shrink-0 rounded-full border-2 transition-colors",
          checked ? "border-signal bg-signal" : "border-paper-edge group-hover:border-ink",
        )}
      />
    </label>
  );
}

function ContextSkeleton({ visible }: { visible: boolean }) {
  return (
    <div className={cn("grid gap-2 transition-opacity sm:grid-cols-2", visible ? "opacity-100" : "opacity-0")} aria-hidden>
      {Array.from({ length: 4 }, (_, i) => (
        <div key={i} className="min-h-16 animate-pulse rounded-tile bg-paper-sunk" />
      ))}
    </div>
  );
}

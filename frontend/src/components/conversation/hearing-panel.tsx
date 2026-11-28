"use client";

import { Hand, Keyboard, LoaderCircle, MessageSquareText, Volume2, VolumeX } from "lucide-react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Notice } from "@/components/ui/notice";
import { Segmented } from "@/components/ui/segmented";
import type { SpeechLang } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { LIMITS } from "@/lib/settings";
import { cn } from "@/lib/utils";
import { WordReveal } from "@/components/motion/effects";
import { MicButton } from "./mic-button";
import type { ConversationModel, ThreadItem } from "./use-conversation";

// Each language named in its own script. ar-MA recognises Darija and Standard Arabic alike.
const SPEECH_OPTIONS = [
  { value: "ar-MA" as const, label: "الدارجة · العربية", lang: "ar" },
  { value: "fr-FR" as const, label: "Français", lang: "fr" },
];

/**
 * The staff member's turn, as a messenger thread: the deaf person's messages arrive as bubbles (the
 * newest one large), the staff member's replies sit on the other side, and the composer is docked at the
 * bottom where a thumb reaches it. The thread lives in memory for this conversation only.
 */
export function HearingPanel({ model }: { model: ConversationModel }) {
  const t = useT();
  const { message, voice, mic, deaf, actions, speechLang, setSpeechLang, thread } = model;
  const [typing, setTyping] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);
  const phase = deaf.phase.kind;
  const signing = phase === "recording" || phase === "reading" || phase === "review" || phase === "sending";
  const busyMic = mic.kind === "recording" || mic.kind === "processing" || mic.kind === "starting";
  const canListen = message !== null && message.kind !== "glosses";
  const latestDeafId = [...thread].reverse().find((item) => item.from === "deaf")?.id;

  // Keep the newest bubble in view, the way every messenger does.
  useEffect(() => {
    endRef.current?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [thread.length, signing]);

  return (
    <div className="flex h-full min-h-0 flex-col bg-paper">
      <section
        aria-labelledby="hearing-message"
        aria-live="polite"
        // Focusable so a keyboard user can scroll a long thread on a small screen.
        tabIndex={0}
        className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto px-4 pt-5 pb-4"
      >
        <h3 id="hearing-message" className="sr-only">
          {t.hearing.title}
        </h3>

        {thread.length === 0 && !signing && (
          <div className="grid flex-1 place-items-center text-center">
            <div className="flex flex-col items-center gap-5">
              <span aria-hidden className="grid size-20 place-items-center rounded-full bg-surface shadow-card">
                <MessageSquareText className="size-9 text-ink-soft" strokeWidth={1.75} />
              </span>
              <p className="max-w-[16ch] text-2xl text-ink-soft">{t.hearing.waiting}</p>
            </div>
          </div>
        )}

        <AnimatePresence initial={false}>
          {thread.map((item) => (
            <Bubble key={item.id} item={item} latest={item.id === latestDeafId} fromPhraseLabel={t.hearing.fromPhrase} uncertainNote={t.hearing.uncertainNote} glossNote={t.hearing.translationFailed} signedFrom={t.hearing.signedFrom} />
          ))}
        </AnimatePresence>

        {signing && (
          <div role="status" aria-label={phase === "review" || phase === "sending" ? t.hearing.reviewing : t.hearing.signingNow} className="flex items-end gap-2 self-start">
            <Avatar />
            <span className="flex h-12 items-center gap-1.5 rounded-3xl rounded-es-md bg-surface px-5 shadow-card">
              {[0, 1, 2].map((i) => (
                <span key={i} aria-hidden className="soft-pulse size-2.5 rounded-full bg-ink-soft" style={{ animationDelay: `${i * 0.18}s` }} />
              ))}
            </span>
          </div>
        )}

        {mic.kind === "failed" && <Notice kind="alert" className="shake text-xl">{t.hearing.micFailed[mic.failure]}</Notice>}
        {mic.kind === "api_failed" && (
          <Notice kind="alert" className="shake text-xl">
            {t.errors[mic.error.code]}
            {mic.error.requestId && <span className="block text-sm text-ink-soft">{t.errors.requestId(mic.error.requestId)}</span>}
            {/* Speech the service cannot transcribe (Darija on some setups): one tap to type the reply instead. */}
            {mic.error.code === "ASR_FAILED" && !typing && (
              <button
                type="button"
                onClick={() => setTyping(true)}
                className="mt-3 flex min-h-12 items-center gap-2 rounded-full bg-ink px-5 text-lg font-semibold text-paper transition-transform active:scale-95"
              >
                <Keyboard aria-hidden className="size-5" />
                {t.hearing.typeInstead}
              </button>
            )}
          </Notice>
        )}
        <div ref={endRef} />
      </section>

      <footer className="flex shrink-0 flex-col gap-5 rounded-t-[28px] bg-surface px-5 pt-4 pb-[max(1.25rem,env(safe-area-inset-bottom))] shadow-dock">
        {typing ? (
          <TypedReply
            onCancel={() => setTyping(false)}
            onSend={(text) => {
              actions.sendTyped(text);
              setTyping(false);
            }}
          />
        ) : (
          <>
            <Segmented<SpeechLang> legend={t.hearing.speechLang} hideLegend value={speechLang} options={SPEECH_OPTIONS} onChange={setSpeechLang} disabled={busyMic} />
            <div className="grid grid-cols-3 items-end">
              <div className="justify-self-center">
                <IconButton
                  tone="ghost"
                  caption="lg"
                  label={t.hearing.listen}
                  title={voice === "unavailable" ? t.hearing.voiceUnavailable : undefined}
                  disabled={!canListen || voice === "loading" || busyMic}
                  onClick={() => message && message.kind !== "glosses" && actions.speak(message.text)}
                  icon={
                    voice === "loading" ? (
                      <LoaderCircle className="size-8 animate-spin motion-reduce:animate-none" />
                    ) : voice === "unavailable" ? (
                      // Voice failed: the button says so with its icon; pressing it tries again.
                      <VolumeX className="size-8 rtl:-scale-x-100" />
                    ) : (
                      <Volume2 className={cn("size-8 rtl:-scale-x-100", voice === "playing" && "soft-pulse")} />
                    )
                  }
                />
              </div>
              <div className="justify-self-center">
                <MicButton mic={mic} disabled={false} onStart={actions.startMic} onStop={actions.stopMic} />
              </div>
              <div className="justify-self-center">
                <IconButton tone="ghost" caption="lg" label={t.hearing.typeInstead} disabled={busyMic} onClick={() => setTyping(true)} icon={<Keyboard className="size-8" />} />
              </div>
            </div>
          </>
        )}
      </footer>
    </div>
  );
}

function Avatar() {
  return (
    <span aria-hidden className="grid size-9 shrink-0 place-items-center rounded-full bg-ink text-paper">
      <Hand className="size-4.5" strokeWidth={2.25} />
    </span>
  );
}

function Bubble({
  item,
  latest,
  fromPhraseLabel,
  uncertainNote,
  glossNote,
  signedFrom,
}: {
  item: ThreadItem;
  latest: boolean;
  fromPhraseLabel: string;
  uncertainNote: string;
  glossNote: string;
  signedFrom: string;
}) {
  const deaf = item.from === "deaf";
  return (
    <motion.div
      layout
      initial={deaf ? { opacity: 0, y: 12, scale: 0.98 } : { opacity: 0, y: 28, x: 16, scale: 0.92 }}
      animate={{ opacity: 1, y: 0, x: 0, scale: 1 }}
      transition={{ type: "spring", stiffness: 420, damping: 34 }}
      className={cn("flex items-end gap-2", deaf ? "self-start" : "self-end", deaf && latest ? "w-full" : "max-w-[88%]")}
    >
      {deaf && <Avatar />}
      <div
        className={cn(
          "min-w-0 rounded-3xl px-5 py-3.5",
          deaf && latest && "flex-1",
          deaf ? "rounded-es-md bg-surface text-ink shadow-card" : "rounded-ee-md bg-ink text-paper",
        )}
      >
        {item.kind === "phrase" && <p className="mb-1 text-base font-semibold text-ink-soft">{fromPhraseLabel}</p>}
        {item.kind === "glosses" && <p className="mb-1 text-base font-semibold text-alert">{glossNote}</p>}
        {deaf && item.signs.length > 0 && (
          <ul aria-label={signedFrom} className="mb-2.5 flex flex-wrap gap-1.5">
            {item.signs.map((s, i) => (
              <motion.li
                key={`${i}-${s.glossId}`}
                initial={latest ? { opacity: 0, y: 6, scale: 0.9 } : false}
                animate={{ opacity: 1, y: 0, scale: 1 }}
                transition={{ type: "spring", stiffness: 480, damping: 28, delay: Math.min(i, 4) * 0.08 }}
                className={cn("flex items-center gap-1.5 rounded-full px-3 py-1 text-xl font-semibold", latest ? "bg-signal/10 text-ink" : "bg-paper-sunk text-ink-soft")}
              >
                <Hand aria-hidden className={cn("size-4.5", latest && "text-signal")} strokeWidth={2.25} />
                <span dir="auto">{s.gloss}</span>
              </motion.li>
            ))}
          </ul>
        )}
        <p className={cn(deaf && latest ? "text-[32px] leading-[1.3] font-semibold" : deaf ? "text-2xl leading-snug font-medium text-ink-soft" : "text-2xl leading-snug font-semibold")}>
          {deaf && latest ? <WordReveal text={item.text} delay={item.signs.length > 0 ? 0.15 + Math.min(item.signs.length, 4) * 0.08 : 0} /> : item.text}
        </p>
        {latest && item.uncertain.length > 0 && (
          <p className="mt-2 text-xl leading-snug text-ink-soft">
            {uncertainNote}{" "}
            {item.uncertain.map((g, i) => (
              <span key={g} className="marker me-2 font-semibold text-ink" style={{ "--marker-delay": `${450 + i * 120}ms` } as React.CSSProperties}>
                {g}
              </span>
            ))}
          </p>
        )}
      </div>
    </motion.div>
  );
}

function TypedReply({ onSend, onCancel }: { onSend(text: string): void; onCancel(): void }) {
  const t = useT();
  const [text, setText] = useState("");
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const value = text.trim();
    if (value) onSend(value);
  };
  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <label className="sr-only" htmlFor="typed-reply">
        {t.hearing.typePlaceholder}
      </label>
      <textarea
        id="typed-reply"
        autoFocus
        rows={3}
        maxLength={LIMITS.glossMaxChars}
        value={text}
        onChange={(e) => setText(e.target.value)}
        placeholder={t.hearing.typePlaceholder}
        className="w-full resize-none rounded-2xl bg-paper p-4 text-2xl text-ink caret-signal ring-1 ring-paper-line placeholder:text-ink-soft focus-visible:ring-2 focus-visible:ring-ink"
      />
      <div className="grid grid-cols-2 gap-3">
        <Button variant="ghost" size="lg" onClick={onCancel} className="rounded-2xl bg-paper-sunk text-xl">
          {t.hearing.typeCancel}
        </Button>
        <Button type="submit" variant="signal" size="lg" disabled={!text.trim()} className="rounded-2xl text-xl font-bold">
          {t.hearing.typeSend}
        </Button>
      </div>
    </form>
  );
}

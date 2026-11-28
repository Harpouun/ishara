"use client";

import { Keyboard, LoaderCircle, MessageSquareText, Volume2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { IconButton } from "@/components/ui/icon-button";
import { Notice } from "@/components/ui/notice";
import { Segmented } from "@/components/ui/segmented";
import type { SpeechLang } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { LIMITS } from "@/lib/settings";
import { cn } from "@/lib/utils";
import { MicButton } from "./mic-button";
import type { ConversationModel } from "./use-conversation";

// Each language named in its own script. ar-MA recognises Darija and Standard Arabic alike.
const SPEECH_OPTIONS = [
  { value: "ar-MA" as const, label: "الدارجة · العربية", lang: "ar" },
  { value: "fr-FR" as const, label: "Français", lang: "fr" },
];

/** Three quiet dots: "someone is busy on the other side", without using the action color. */
function TypingDots() {
  return (
    <span aria-hidden className="flex gap-1">
      {[0, 1, 2].map((i) => (
        <span key={i} className="soft-pulse size-2 rounded-full bg-paper-soft" style={{ animationDelay: `${i * 0.2}s` }} />
      ))}
    </span>
  );
}

/**
 * The staff member's turn: what the deaf person said, in large type at the top, and the three ways to
 * answer docked at the bottom where a thumb reaches them (listen again, speak, write).
 */
export function HearingPanel({ model }: { model: ConversationModel }) {
  const t = useT();
  const { message, voice, mic, deaf, actions, speechLang, setSpeechLang, reply } = model;
  const [typing, setTyping] = useState(false);
  const phase = deaf.phase.kind;
  const activity = phase === "recording" || phase === "reading" ? t.hearing.signingNow : phase === "review" || phase === "sending" ? t.hearing.reviewing : null;
  const busyMic = mic.kind === "recording" || mic.kind === "processing" || mic.kind === "starting";
  const canListen = message !== null && message.kind !== "glosses";

  return (
    <div className="grain grain-ink surface-ink flex h-full min-h-0 flex-col bg-ink text-paper">
      <section
        aria-labelledby="hearing-message"
        aria-live="polite"
        // Focusable so a keyboard user can scroll a long message on a small screen.
        tabIndex={0}
        className="flex min-h-0 flex-1 flex-col gap-5 overflow-y-auto px-5 pt-6 pb-5"
      >
        <h3 id="hearing-message" className="text-2xl font-medium text-paper-soft">
          {message?.kind === "phrase" ? t.hearing.fromPhrase : t.hearing.title}
        </h3>

        {activity && (
          <p className="flex items-center gap-3 text-2xl font-medium text-paper-soft" role="status">
            <TypingDots />
            {activity}
          </p>
        )}

        {!message && !activity && (
          <div className="grid flex-1 place-items-center py-6 text-center">
            <div className="flex flex-col items-center gap-5">
              <span aria-hidden className="grid size-20 place-items-center rounded-full bg-ink-raised">
                <MessageSquareText className="size-10 text-paper-soft" strokeWidth={1.75} />
              </span>
              <p className="max-w-[16ch] text-2xl text-paper-soft">{t.hearing.waiting}</p>
            </div>
          </div>
        )}

        {(message?.kind === "translation" || message?.kind === "phrase") && <p className="text-message font-semibold">{message.text}</p>}

        {message?.kind === "translation" && message.uncertain.length > 0 && (
          <p className="text-2xl leading-snug text-paper-soft">
            {t.hearing.uncertainNote}{" "}
            {message.uncertain.map((g) => (
              <span key={g} className="me-2 font-medium text-paper underline decoration-paper-soft decoration-dashed decoration-2 underline-offset-[6px]">
                {g}
              </span>
            ))}
          </p>
        )}

        {message?.kind === "glosses" && (
          <>
            <Notice kind="alert" tone="ink">
              {t.hearing.translationFailed}
            </Notice>
            <p className="text-message font-semibold">{message.glosses.join(" · ")}</p>
          </>
        )}

        {voice === "unavailable" && canListen && <p className="text-2xl text-paper-soft">{t.hearing.voiceUnavailable}</p>}

        {reply && (
          <div className="mt-auto rounded-2xl bg-ink-raised p-4">
            <p className="text-2xl leading-snug">
              <span className="text-paper-soft">{t.hearing.youSaid} </span>
              {reply.transcript}
            </p>
          </div>
        )}

        {mic.kind === "failed" && (
          <Notice kind="alert" tone="ink" className="text-2xl">
            {t.hearing.micFailed[mic.failure]}
          </Notice>
        )}
        {mic.kind === "api_failed" && (
          <Notice kind="alert" tone="ink" className="text-2xl">
            {t.errors[mic.error.code]}
            {mic.error.requestId && <span className="block text-base text-paper-soft">{t.errors.requestId(mic.error.requestId)}</span>}
          </Notice>
        )}
      </section>

      <footer className="flex shrink-0 flex-col gap-5 border-t border-ink-line px-5 pt-4 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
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
            <Segmented<SpeechLang>
              legend={t.hearing.speechLang}
              hideLegend
              tone="ink"
              value={speechLang}
              options={SPEECH_OPTIONS}
              onChange={setSpeechLang}
              disabled={busyMic}
            />
            <div className="grid grid-cols-3 items-end">
              <div className="justify-self-center">
                <IconButton
                  tone="outline-ink"
                  caption="lg"
                  label={t.hearing.listen}
                  disabled={!canListen || voice === "loading" || busyMic}
                  onClick={() => message && message.kind !== "glosses" && actions.speak(message.text)}
                  icon={
                    voice === "loading" ? (
                      <LoaderCircle className="size-8 animate-spin motion-reduce:animate-none" />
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
                <IconButton
                  tone="outline-ink"
                  caption="lg"
                  label={t.hearing.typeInstead}
                  disabled={busyMic}
                  onClick={() => setTyping(true)}
                  icon={<Keyboard className="size-8" />}
                />
              </div>
            </div>
          </>
        )}
      </footer>
    </div>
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
        className="w-full resize-none rounded-2xl border-2 border-ink-line bg-ink-raised p-4 text-2xl text-paper caret-signal placeholder:text-paper-soft/70 focus-visible:border-paper"
      />
      <div className="grid grid-cols-2 gap-3">
        <Button variant="ghost" size="lg" onClick={onCancel} className="text-xl">
          {t.hearing.typeCancel}
        </Button>
        <Button type="submit" variant="signal" size="lg" disabled={!text.trim()} className="text-xl">
          {t.hearing.typeSend}
        </Button>
      </div>
    </form>
  );
}

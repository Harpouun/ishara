"use client";

import { Keyboard, LoaderCircle, Volume2 } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { Segmented } from "@/components/ui/segmented";
import type { SpeechLang } from "@/lib/api/types";
import { useT } from "@/lib/i18n/provider";
import { LIMITS } from "@/lib/settings";
import { MicButton } from "./mic-button";
import type { ConversationModel } from "./use-conversation";

// Each language named in its own script. ar-MA recognises Darija and Standard Arabic alike.
const SPEECH_OPTIONS = [
  { value: "ar-MA" as const, label: "الدارجة", lang: "ar-MA" },
  {
    value: "fr-FR" as const,
    // Narrow halves show "FR"; the hidden span keeps the accessible name "Français" either way.
    label: (
      <>
        <span aria-hidden className="@md/hearing:hidden">FR</span>
        <span className="sr-only @md/hearing:not-sr-only">Français</span>
      </>
    ),
    lang: "fr",
  },
];

/** Three quiet dots: "someone is busy on the other side", without using the action color. */
function TypingDots() {
  return (
    <span aria-hidden className="flex gap-1">
      {[0, 1, 2].map((i) => (
        <span key={i} className="signer-dot size-2 rounded-full bg-paper-soft" style={{ animationDelay: `${i * 0.2}s` }} />
      ))}
    </span>
  );
}

/** The hearing person's half: what the deaf person said, in large type, then the tools to answer. */
export function HearingPanel({ model }: { model: ConversationModel }) {
  const t = useT();
  const { message, voice, mic, deaf, actions, speechLang, setSpeechLang, reply } = model;
  const [typing, setTyping] = useState(false);
  const phase = deaf.phase.kind;
  const activity = phase === "signing" || phase === "reading" ? t.hearing.signingNow : phase === "review" || phase === "sending" ? t.hearing.reviewing : null;

  return (
    <div className="grain grain-ink surface-ink @container/hearing flex h-full min-h-0 flex-col bg-ink text-paper">
      <section
        aria-labelledby="hearing-message"
        aria-live="polite"
        // Focusable so a keyboard user can scroll a long message on a small screen.
        tabIndex={0}
        className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-4 @2xl/hearing:p-7"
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

        {!message && <p className="text-display font-medium text-paper-soft">{t.hearing.waiting}</p>}

        {message?.kind === "translation" && (
          <>
            <p className="text-message font-semibold">{message.text}</p>
            {message.uncertain.length > 0 && (
              <p className="text-2xl text-paper-soft">
                {t.hearing.uncertainNote}{" "}
                {message.uncertain.map((g) => (
                  <span key={g} className="me-2 font-medium text-paper underline decoration-paper-soft decoration-dashed decoration-2 underline-offset-[6px]">
                    {g}
                  </span>
                ))}
              </p>
            )}
          </>
        )}

        {message?.kind === "phrase" && <p className="text-message font-semibold">{message.text}</p>}

        {message?.kind === "glosses" && (
          <div className="flex flex-col gap-3">
            <Notice kind="alert" tone="ink">
              {t.hearing.translationFailed}
            </Notice>
            <p className="text-message font-semibold">{message.glosses.join(" · ")}</p>
          </div>
        )}

        {message && message.kind !== "glosses" && (
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="outline" size="lg" disabled={voice === "loading"} onClick={() => actions.speak(message.text)}>
              {voice === "loading" ? (
                <LoaderCircle aria-hidden className="size-5 animate-spin motion-reduce:animate-none" />
              ) : (
                <Volume2 aria-hidden className="size-5 rtl:-scale-x-100" />
              )}
              {t.hearing.listen}
            </Button>
            {voice === "unavailable" && <p className="text-2xl text-paper-soft">{t.hearing.voiceUnavailable}</p>}
          </div>
        )}
      </section>

      <section className="flex shrink-0 flex-col gap-3 border-t-2 border-ink-line px-4 py-3 @2xl/hearing:px-7 @2xl/hearing:py-5">
        {reply && (
          <p className="text-2xl">
            <span className="text-paper-soft">{t.hearing.youSaid} </span>
            {reply.transcript}
          </p>
        )}
        {mic.kind === "failed" && <Notice kind="alert" tone="ink">{t.hearing.micFailed[mic.failure]}</Notice>}
        {mic.kind === "api_failed" && (
          <Notice kind="alert" tone="ink">
            {t.errors[mic.error.code]}
            {mic.error.requestId && <span className="block text-sm text-paper-soft">{t.errors.requestId(mic.error.requestId)}</span>}
          </Notice>
        )}

        {typing ? (
          <TypedReply
            onCancel={() => setTyping(false)}
            onSend={(text) => {
              actions.sendTyped(text);
              setTyping(false);
            }}
          />
        ) : (
          <div className="flex items-center justify-between gap-3 @2xl/hearing:gap-6">
            <Segmented<SpeechLang>
              legend={t.hearing.speechLang}
              hideLegend
              tone="ink"
              value={speechLang}
              options={SPEECH_OPTIONS}
              onChange={setSpeechLang}
              disabled={mic.kind === "recording" || mic.kind === "processing"}
            />
            <MicButton mic={mic} disabled={false} onStart={actions.startMic} onStop={actions.stopMic} />
            <Button
              variant="outline"
              size="lg"
              className="max-@xl/hearing:size-14 max-@xl/hearing:px-0"
              aria-label={t.hearing.typeInstead}
              disabled={mic.kind === "recording" || mic.kind === "processing"}
              onClick={() => setTyping(true)}
            >
              <Keyboard aria-hidden className="size-6" />
              <span className="max-@xl/hearing:sr-only">{t.hearing.typeInstead}</span>
            </Button>
          </div>
        )}
      </section>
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
        className="w-full resize-none rounded-tile border-2 border-ink-line bg-ink-raised p-4 text-2xl text-paper placeholder:text-paper-soft/70 focus-visible:border-signal"
      />
      <div className="flex flex-wrap gap-2">
        <Button type="submit" variant="signal" size="lg" disabled={!text.trim()}>
          {t.hearing.typeSend}
        </Button>
        <Button variant="ghost" size="lg" onClick={onCancel}>
          {t.hearing.typeCancel}
        </Button>
      </div>
    </form>
  );
}

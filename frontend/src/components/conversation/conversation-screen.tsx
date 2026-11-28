"use client";

import { FlipVertical2, Power } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { DemoBadge, Wordmark } from "@/components/app-header";
import { SignerDots } from "@/components/signer-dots";
import { Button } from "@/components/ui/button";
import { NamedIcon } from "@/components/ui/icon";
import { Notice } from "@/components/ui/notice";
import { LangScope, useLang, useT } from "@/lib/i18n/provider";
import { useAppState, type Conversation } from "@/lib/state/app-state";
import { useOnline } from "@/lib/use-online";
import { cn } from "@/lib/utils";
import { DeafPanel } from "./deaf-panel";
import { HearingPanel } from "./hearing-panel";
import { useConversation } from "./use-conversation";

export function ConversationScreen() {
  const { conversation, uiLang } = useAppState();
  if (!conversation) {
    return (
      <LangScope lang={uiLang} as="main" className="grain grid min-h-dvh place-items-center px-6">
        <NoSession />
      </LangScope>
    );
  }
  // Keyed by session so a new conversation always starts from a clean state.
  return <ActiveConversation key={conversation.session.session_id} conversation={conversation} />;
}

function NoSession() {
  const t = useT();
  return (
    <div className="flex max-w-md flex-col items-center gap-6 text-center">
      <SignerDots still className="w-28 opacity-80" />
      <h1 className="text-display font-semibold">{t.conversation.noSession}</h1>
      <Link href="/" className="inline-flex min-h-14 items-center rounded-full bg-signal px-6 text-lg font-medium text-on-signal">
        {t.conversation.newConversation}
      </Link>
    </div>
  );
}

function ActiveConversation({ conversation }: { conversation: Conversation }) {
  const router = useRouter();
  const { uiLang, setConversation } = useAppState();
  const videoRef = useRef<HTMLVideoElement>(null);
  const model = useConversation(conversation, uiLang, videoRef);
  // Facing away suits a phone or tablet lying flat on the counter (portrait). On a landscape screen both
  // people usually look at it from the same side, so it starts upright; the toggle switches either way.
  const [faceAway, setFaceAway] = useState(() => window.matchMedia("(orientation: portrait)").matches);
  const [phrasesOpen, setPhrasesOpen] = useState(false);
  const { close } = model.actions;

  const end = useCallback(() => {
    close();
    setConversation(null);
    router.replace("/");
  }, [close, router, setConversation]);

  return (
    <main className="grid h-dvh grid-rows-[minmax(0,0.8fr)_auto_minmax(0,1.2fr)] overflow-hidden bg-paper landscape:grid-cols-[minmax(0,1fr)_auto_minmax(0,1.15fr)] landscape:grid-rows-1">
      <LangScope lang={conversation.outputLang} as="section" className={cn("min-h-0 min-w-0", faceAway && "face-away")}>
        <HearingHeading />
        <HearingPanel model={model} />
      </LangScope>

      <LangScope lang={uiLang} className="min-w-0">
        <PageTitle />
        <ControlBar conversation={conversation} faceAway={faceAway} setFaceAway={setFaceAway} onEnd={end} />
      </LangScope>

      <LangScope lang={uiLang} as="section" className="grain min-h-0 min-w-0">
        <DeafHeading />
        <DeafPanel model={model} videoRef={videoRef} phrasesOpen={phrasesOpen} setPhrasesOpen={setPhrasesOpen} onEnd={end} />
      </LangScope>

      {model.expired && (
        <LangScope lang={uiLang} className="fixed inset-0 z-50 grid place-items-center bg-paper/95 px-6">
          <Expired onEnd={end} />
        </LangScope>
      )}
    </main>
  );
}

function HearingHeading() {
  return <h2 className="sr-only">{useT().conversation.hearingSide}</h2>;
}

function DeafHeading() {
  return <h2 className="sr-only">{useT().conversation.deafSide}</h2>;
}

function PageTitle() {
  const t = useT();
  return <h1 className="sr-only">{`${t.appName}: ${t.conversation.deafSide} / ${t.conversation.hearingSide}`}</h1>;
}

function ControlBar({
  conversation,
  faceAway,
  setFaceAway,
  onEnd,
}: {
  conversation: Conversation;
  faceAway: boolean;
  setFaceAway(v: boolean): void;
  onEnd(): void;
}) {
  const t = useT();
  const lang = useLang();
  const online = useOnline();
  const [confirming, setConfirming] = useState(false);

  return (
    <div className="flex flex-wrap items-center justify-between gap-2 border-y-2 border-ink bg-paper px-3 py-2 landscape:h-full landscape:flex-col landscape:flex-nowrap landscape:justify-start landscape:border-x-2 landscape:border-y-0 landscape:py-4">
      <div className="flex items-center gap-2 landscape:flex-col">
        <Wordmark className="hidden text-base sm:inline landscape:hidden" />
        <span className="inline-flex min-h-10 items-center gap-2 rounded-full bg-paper-sunk px-3 text-base font-medium">
          <NamedIcon name={conversation.context.icon} className="size-5" />
          {conversation.context.label[lang]}
        </span>
        <span className="hidden sm:inline-flex">
          <DemoBadge />
        </span>
      </div>

      {!online && (
        <Notice kind="offline" className="order-last w-full py-2 text-sm landscape:order-none">
          {t.offline}
        </Notice>
      )}

      <div className="flex items-center gap-2 landscape:mt-auto landscape:flex-col">
        <Button
          variant={faceAway ? "solid" : "outline"}
          aria-pressed={faceAway}
          onClick={() => setFaceAway(!faceAway)}
          aria-label={t.conversation.flip}
          title={t.conversation.flip}
          className="size-12 px-0"
        >
          <FlipVertical2 aria-hidden className="size-5" />
        </Button>
        {confirming ? (
          <div role="group" aria-label={t.conversation.endConfirm} className="flex items-center gap-2 landscape:flex-col">
            <span className="text-base font-medium">{t.conversation.endConfirm}</span>
            <Button variant="solid" onClick={onEnd}>
              {t.conversation.endYes}
            </Button>
            <Button variant="outline" onClick={() => setConfirming(false)} autoFocus>
              {t.conversation.endNo}
            </Button>
          </div>
        ) : (
          <Button variant="outline" onClick={() => setConfirming(true)} aria-label={t.conversation.end} className="max-[400px]:size-12 max-[400px]:px-0">
            <Power aria-hidden className="size-5" />
            <span className="max-[400px]:sr-only">{t.conversation.end}</span>
          </Button>
        )}
      </div>
    </div>
  );
}

function Expired({ onEnd }: { onEnd(): void }) {
  const t = useT();
  return (
    <div role="alertdialog" aria-labelledby="expired-title" className="flex max-w-md flex-col items-center gap-6 text-center">
      <SignerDots still className="w-24 opacity-80" />
      <h2 id="expired-title" className="text-display font-semibold">
        {t.conversation.expired}
      </h2>
      <Button variant="signal" size="xl" onClick={onEnd} autoFocus>
        {t.conversation.newConversation}
      </Button>
    </div>
  );
}


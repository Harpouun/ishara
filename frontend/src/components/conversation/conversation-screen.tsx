"use client";

import { ArrowLeftRight, FlipVertical2, Power, WifiOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { DemoBadge } from "@/components/app-header";
import { Button } from "@/components/ui/button";
import { PlaceIcon } from "@/components/ui/place-icon";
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
  // The phone lies flat on the counter between the two people, so the staff half starts turned toward them.
  const [faceAway, setFaceAway] = useState(true);
  const [phrasesOpen, setPhrasesOpen] = useState(false);
  const { close } = model.actions;

  const end = useCallback(() => {
    close();
    setConversation(null);
    router.replace("/");
  }, [close, router, setConversation]);

  const hearingTurn = model.view === "hearing";

  // One turn on screen at a time: the deaf person records, then the screen switches to the staff member
  // to read and reply, then back. The deaf view stays mounted while hidden so the live camera keeps running.
  return (
    <main className="grid h-dvh grid-rows-[auto_minmax(0,1fr)] overflow-hidden bg-paper">
      <LangScope lang={uiLang} className="min-w-0">
        <PageTitle />
        <ControlBar
          conversation={conversation}
          hearingTurn={hearingTurn}
          onSwitchTurn={() => model.setView(hearingTurn ? "deaf" : "hearing")}
          faceAway={faceAway}
          setFaceAway={setFaceAway}
          onEnd={end}
        />
      </LangScope>

      <LangScope lang={uiLang} as="section" className={cn("grain min-h-0 min-w-0", hearingTurn && "hidden")}>
        <DeafHeading />
        <DeafPanel model={model} videoRef={videoRef} phrasesOpen={phrasesOpen} setPhrasesOpen={setPhrasesOpen} onEnd={end} />
      </LangScope>

      {hearingTurn && (
        <LangScope lang={conversation.outputLang} as="section" className={cn("min-h-0 min-w-0", faceAway && "face-away")}>
          <HearingHeading />
          <HearingPanel model={model} />
        </LangScope>
      )}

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
  hearingTurn,
  onSwitchTurn,
  faceAway,
  setFaceAway,
  onEnd,
}: {
  conversation: Conversation;
  hearingTurn: boolean;
  onSwitchTurn(): void;
  faceAway: boolean;
  setFaceAway(v: boolean): void;
  onEnd(): void;
}) {
  const t = useT();
  const lang = useLang();
  const online = useOnline();
  const [confirming, setConfirming] = useState(false);

  return (
    <div className="flex items-center justify-between gap-2 border-b-2 border-ink bg-paper px-3 py-2">
      <div className="flex min-w-0 items-center gap-2">
                <span className="inline-flex min-h-12 min-w-0 items-center gap-2 rounded-full bg-paper-sunk py-1 ps-1 pe-3 text-base font-medium">
          <PlaceIcon name={conversation.context.icon} className="size-10" />
          <span className="truncate">{conversation.context.label[lang]}</span>
        </span>
        <span className="hidden sm:inline-flex">
          <DemoBadge />
        </span>
      </div>


      <div className="flex shrink-0 items-center gap-2">
        {!online && (
          // An icon, not a sentence: the bar must stay one row and the deaf person may not read.
          <span role="status" aria-label={t.offline} title={t.offline} className="grid size-12 place-items-center rounded-full bg-ink text-paper">
            <WifiOff aria-hidden className="size-6" strokeWidth={2.25} />
          </span>
        )}
        <Button
          variant="outline"
          onClick={onSwitchTurn}
          aria-label={t.conversation.switchTurn}
          title={t.conversation.switchTurn}
          className="size-12 px-0"
        >
          <ArrowLeftRight aria-hidden className="size-5" />
        </Button>
        {hearingTurn && (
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
        )}
        {confirming ? (
          <div role="group" aria-label={t.conversation.endConfirm} className="flex items-center gap-2">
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
      <h2 id="expired-title" className="text-display font-semibold">
        {t.conversation.expired}
      </h2>
      <Button variant="signal" size="xl" onClick={onEnd} autoFocus>
        {t.conversation.newConversation}
      </Button>
    </div>
  );
}


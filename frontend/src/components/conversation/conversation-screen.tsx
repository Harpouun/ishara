"use client";

import { Hand, Mic, Power, WifiOff } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useRef, useState } from "react";
import { Button } from "@/components/ui/button";
import { PlaceIcon } from "@/components/ui/place-icon";
import { LangScope, useLang, useT } from "@/lib/i18n/provider";
import { useAppState, type Conversation } from "@/lib/state/app-state";
import { useOnline } from "@/lib/use-online";
import { cn } from "@/lib/utils";
import { DeafPanel } from "./deaf-panel";
import { HearingPanel } from "./hearing-panel";
import { useConversation, type View } from "./use-conversation";
import { motion } from "motion/react";

export function ConversationScreen() {
  const { conversation, uiLang } = useAppState();
  if (!conversation) {
    return (
      <LangScope lang={uiLang} as="main" className="grid min-h-dvh place-items-center px-6">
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
  const [phrasesOpen, setPhrasesOpen] = useState(false);
  const [confirmingEnd, setConfirmingEnd] = useState(false);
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
    <main className="relative grid h-dvh grid-rows-[auto_minmax(0,1fr)] overflow-hidden bg-paper">
      {/* On the deaf person's turn the bar floats over the camera; on the staff turn it is a light app bar. */}
      <LangScope lang={uiLang} className={cn("z-20 min-w-0", !hearingTurn && "absolute inset-x-0 top-0")}>
        <PageTitle />
        <ControlBar
          conversation={conversation}
          hearingTurn={hearingTurn}
          onTurn={model.setView}
          onEnd={end}
          confirming={confirmingEnd}
          setConfirming={setConfirmingEnd}
        />
      </LangScope>

      <LangScope lang={uiLang} as="section" className={cn("row-span-2 min-h-0 min-w-0", hearingTurn && "hidden")}>
        <DeafHeading />
        <DeafPanel
          model={model}
          videoRef={videoRef}
          phrasesOpen={phrasesOpen}
          setPhrasesOpen={setPhrasesOpen}
          onEnd={end}
          onEndRequest={() => setConfirmingEnd(true)}
        />
      </LangScope>

      {hearingTurn && (
        <LangScope lang={conversation.outputLang} as="section" className="min-h-0 min-w-0">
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
  onTurn,
  onEnd,
  confirming,
  setConfirming,
}: {
  conversation: Conversation;
  hearingTurn: boolean;
  onTurn(view: View): void;
  onEnd(): void;
  confirming: boolean;
  setConfirming(value: boolean): void;
}) {
  const t = useT();
  const lang = useLang();
  const online = useOnline();

  if (confirming) {
    return (
      <div role="group" aria-label={t.conversation.endConfirm} className="flex min-h-16 items-center gap-2 bg-surface px-3 pt-[max(0.5rem,env(safe-area-inset-top))] pb-2 shadow-card">
        <span className="min-w-0 flex-1 text-base font-semibold">{t.conversation.endConfirm}</span>
        <Button variant="outline" onClick={() => setConfirming(false)} autoFocus>
          {t.conversation.endNo}
        </Button>
        <Button variant="solid" onClick={onEnd}>
          {t.conversation.endYes}
        </Button>
      </div>
    );
  }

  return (
    <div
      className={cn(
        "flex min-h-16 items-center gap-2 px-3 pt-[max(0.5rem,env(safe-area-inset-top))] pb-2",
        hearingTurn ? "bg-paper/90 shadow-[0_1px_0_var(--color-paper-line)] backdrop-blur-xl" : "text-white",
      )}
    >
      <span
        className={cn(
          "inline-flex min-h-12 min-w-0 items-center gap-2 rounded-full py-1 ps-1 pe-3.5 text-base font-semibold",
          hearingTurn ? "bg-surface shadow-card" : "bg-black/35 ring-1 ring-white/20 backdrop-blur-md",
        )}
      >
        <PlaceIcon name={conversation.context.icon} className="size-9" />
        <span className="truncate">{conversation.context.label[lang]}</span>
      </span>
      <span className="flex-1" />
      {!online && (
        // An icon, not a sentence: the bar must stay one row and the deaf person may not read.
        <span role="status" aria-label={t.offline} title={t.offline} className="grid size-10 shrink-0 place-items-center rounded-full bg-ink text-paper">
          <WifiOff aria-hidden className="size-5" strokeWidth={2.25} />
        </span>
      )}
      <TurnSwitch hearingTurn={hearingTurn} onTurn={onTurn} label={t.conversation.switchTurn} deafLabel={t.conversation.deafSide} hearingLabel={t.conversation.hearingSide} />
      {/* On the deaf person's turn, End sits in the camera's bottom bar instead, away from the turn switch. */}
      {hearingTurn && (
      <button
        type="button"
        onClick={() => setConfirming(true)}
        aria-label={t.conversation.end}
        title={t.conversation.end}
        className={cn(
          "grid size-12 shrink-0 place-items-center rounded-full transition-transform duration-150 active:scale-95",
          hearingTurn ? "bg-surface shadow-card" : "bg-black/35 ring-1 ring-white/20 backdrop-blur-md",
        )}
      >
        <Power aria-hidden className="size-5.5" strokeWidth={2.25} />
      </button>
      )}
    </div>
  );
}

/** Whose turn the screen shows, as two pictures: a hand for the deaf person, a microphone for the staff. */
function TurnSwitch({
  hearingTurn,
  onTurn,
  label,
  deafLabel,
  hearingLabel,
}: {
  hearingTurn: boolean;
  onTurn(view: View): void;
  label: string;
  deafLabel: string;
  hearingLabel: string;
}) {
  const options = [
    { view: "deaf" as const, active: !hearingTurn, icon: Hand, name: deafLabel },
    { view: "hearing" as const, active: hearingTurn, icon: Mic, name: hearingLabel },
  ];
  return (
    <div
      role="radiogroup"
      aria-label={label}
      className={cn("flex shrink-0 gap-1 rounded-full p-1", hearingTurn ? "bg-paper-sunk" : "bg-black/35 ring-1 ring-white/20 backdrop-blur-md")}
    >
      {options.map(({ view, active, icon: Icon, name }) => (
        <button
          key={view}
          type="button"
          role="radio"
          aria-checked={active}
          aria-label={name}
          title={name}
          onClick={() => onTurn(view)}
          className={cn("relative grid size-11 place-items-center rounded-full", active ? "text-ink" : hearingTurn ? "text-ink-soft" : "text-white")}
        >
          {active && (
            <motion.span
              layoutId="turn-indicator"
              aria-hidden
              transition={{ type: "spring", stiffness: 500, damping: 36 }}
              className={cn("absolute inset-0 rounded-full", hearingTurn ? "bg-surface shadow-card" : "bg-white")}
            />
          )}
          <Icon aria-hidden className="relative size-5" strokeWidth={2.25} />
        </button>
      ))}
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


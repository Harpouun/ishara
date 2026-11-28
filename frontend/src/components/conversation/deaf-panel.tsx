"use client";

import { ArrowDown, Check, Hand, LoaderCircle, MessageSquareText, Mic, RotateCcw, Square, SunDim, VideoOff, WifiOff, X } from "lucide-react";
import { Burst, WordReveal } from "@/components/motion/effects";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useState, type ReactNode, type RefObject } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { Notice } from "@/components/ui/notice";
import { useT } from "@/lib/i18n/provider";
import { CAMERA, TIMING } from "@/lib/settings";
import { cn } from "@/lib/utils";
import { CameraStage } from "./camera-stage";
import { ChipBar, PartialChips } from "./chip-bar";
import { ClipPlayer } from "./clip-player";
import { CAN_RECORD, mergeSegments, type DeafPhase, type SentSign } from "./deaf-state";
import { PhraseGrid } from "./phrase-grid";
import { SignRhythm } from "./sign-rhythm";
import { SignTile } from "./sign-tile";
import type { ConversationModel } from "./use-conversation";

/*
  The deaf person's turn is a camera app: the live image fills the screen and one shutter does the
  work (record, then stop). Checking the signs, watching the reply and choosing a phrase slide up as a
  sheet over the dimmed camera. They may not read, so every state is the camera, an icon or a sign clip;
  words are small captions for people who read.
*/

const BLOCKED = new Set<DeafPhase["kind"]>(["camera_failed", "connect_failed", "model_unavailable", "lost"]);
// "reading" is not here: after Stop the sheet rises at once with the signs read so far.
const BUSY = new Set<DeafPhase["kind"]>(["camera", "connecting", "waiting_worker"]);
const OWN_MESSAGE = new Set<DeafPhase["kind"]>(["recording", "reading", "review", "sending", "sent"]);

export function DeafPanel({
  model,
  videoRef,
  phrasesOpen,
  setPhrasesOpen,
  onEnd,
}: {
  model: ConversationModel;
  videoRef: RefObject<HTMLVideoElement | null>;
  phrasesOpen: boolean;
  setPhrasesOpen(open: boolean): void;
  onEnd(): void;
}) {
  const t = useT();
  const { deaf, reply, phrases, actions } = model;
  const { phase, quality } = deaf;
  // A confirmation shown over a failed camera keeps the failure screen underneath it.
  const basePhase = phase.kind === "sent" ? phase.after : phase;
  const reviewing = phase.kind === "review" || phase.kind === "sending";
  const readingSheet = phase.kind === "reading";
  // A translated message stays on the deaf screen until the hand-over, so they see what was said for them.
  const translated = phase.kind === "sent" && phase.signs.length > 0;
  // A staff reply is always shown, even before the worker is ready or with a failed camera; only the
  // deaf person's own message in progress (recording to sending) takes priority.
  const showingReply = reply !== null && reply.status !== "glossing" && !OWN_MESSAGE.has(phase.kind);
  const sheetOpen = phrasesOpen || reviewing || readingSheet || translated || showingReply;
  const blocked = BLOCKED.has(basePhase.kind);
  const recording = phase.kind === "recording";
  // Pulse rings invite a first-time user to the shutter, then stay out of the way.
  const [hasRecorded, setHasRecorded] = useState(false);
  // Each new conversation opens on the rhythm notice (one sign, then a pause). The record button only
  // appears once the person taps OK. This panel stays mounted across turns, so it shows once per conversation.
  const [coachSeen, setCoachSeen] = useState(false);
  const coachOpen = !coachSeen && !blocked && !sheetOpen;

  return (
    <div className="relative h-full min-h-0 overflow-hidden bg-ink text-white">
      <CameraStage videoRef={videoRef} phase={basePhase.kind} guide={phase.kind === "ready" && !sheetOpen && !coachOpen} />

      {/* Scrims keep the floating controls readable over any background. */}
      <span aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-36 bg-gradient-to-b from-black/60 to-transparent" />
      <span aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-72 bg-gradient-to-t from-black/80 via-black/40 to-transparent" />

      {recording && <RecordingTimer startedAt={phase.startedAt} />}
      {/* While recording, the rhythm keeps running quietly under the timer as a reminder. */}
      {recording && (
        <SignRhythm
          size="sm"
          className="absolute inset-x-0 top-[8.75rem]"
          beat={phase.segments.reduce((n, s) => n + s.signs.length, 0) + (phase.partial?.signs.length ?? 0)}
        />
      )}

      <AnimatePresence>
        {coachOpen && (
          <div key="coach" className="absolute inset-0 grid place-items-center px-5">
            <motion.section
              role="dialog"
              aria-label={t.signing.coachTitle}
              initial={{ opacity: 0, y: 16, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 24, scale: 0.96 }}
              transition={{ duration: 0.3, ease: [0.05, 0.7, 0.1, 1] }}
              className="flex w-full max-w-sm flex-col items-center gap-6 rounded-[28px] bg-black/60 px-5 pt-8 pb-6 text-center ring-1 ring-white/15 backdrop-blur-xl"
            >
              <SignRhythm size="lg" />
              <p className="text-[22px] leading-snug font-bold text-white">{t.signing.coachTitle}</p>
              <IconButton tone="signal" onDark icon={<Check className="size-8" strokeWidth={3} />} label={t.signing.coachOk} onClick={() => setCoachSeen(true)} />
            </motion.section>
          </div>
        )}
      </AnimatePresence>

      <AnimatePresence>
        {!blocked && !sheetOpen && !recording && (quality || phase.kind === "nothing" || phase.kind === "worker_error") && (
          <ToastDrop key={quality ? `q-${quality.reason}` : phase.kind}>
            <GlassPill
              icon={quality?.reason === "low_fps" || quality?.reason === "too_dark" ? <SunDim className="size-5" /> : quality ? <Hand className="size-5" /> : <RotateCcw className="size-5" />}
              label={quality ? t.signing.quality[quality.reason] : phase.kind === "nothing" ? t.signing.nothingRecognized : phase.kind === "worker_error" ? t.signing.workerError[phase.code] : ""}
              detail={quality?.reason === "low_fps" && quality.fps !== undefined ? t.camera.slowHint(quality.fps) : undefined}
            />
          </ToastDrop>
        )}
      </AnimatePresence>

      {BUSY.has(phase.kind) && !coachOpen && !sheetOpen && (
        <div className="absolute inset-0 grid place-items-center">
          <GlassPill icon={<LoaderCircle className="size-6 animate-spin motion-reduce:animate-none" />} label={statusLabel(phase, t)} shimmer />
        </div>
      )}

      <AnimatePresence>{phase.kind === "sent" && !translated && <SentBurst key="sent" text={phase.text} />}</AnimatePresence>

      {blocked && <Blocked phase={basePhase} onRetryCamera={actions.retryCamera} onPhrases={() => setPhrasesOpen(true)} onEnd={onEnd} />}

      {!blocked && !sheetOpen && !coachOpen && (
        <div className="absolute inset-x-0 bottom-0 flex flex-col items-center gap-5 px-5 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
          {recording && <PartialChips signs={[...phase.segments.flatMap((s) => s.signs), ...(phase.partial?.signs ?? [])]} />}
          {phase.kind === "ready" && <GlassPill icon={<Hand className="size-5 text-[#ff8a7a]" />} label={t.signing.ready} />}

          <div className="grid w-full grid-cols-[1fr_auto_1fr] items-end">
            <div className="justify-self-start">
              {!recording && <IconButton tone="glass" onDark icon={<MessageSquareText className="size-7" />} label={t.phrases.open} onClick={() => setPhrasesOpen(true)} />}
            </div>
            <Shutter
              recording={recording}
              disabled={!recording && !CAN_RECORD.has(phase.kind)}
              startedAt={recording ? phase.startedAt : null}
              invite={!hasRecorded}
              label={recording ? t.signing.stop : t.signing.record}
              onClick={
                recording
                  ? actions.recordStop
                  : () => {
                      setHasRecorded(true);
                      actions.recordStart();
                    }
              }
            />
            <span />
          </div>
        </div>
      )}

      <AnimatePresence>
        {sheetOpen && (
          <Sheet
            key="sheet"
            // The review cannot be swiped away: that would silently discard the signs. It has its own answers.
            onDismiss={phrasesOpen ? () => setPhrasesOpen(false) : showingReply ? actions.dismissReply : undefined}
          >
            {readingSheet ? (
              <ReadingSheet segments={phase.segments} />
            ) : translated ? (
              <Translated text={phase.text} signs={phase.signs} />
            ) : phrasesOpen ? (
              <PhraseGrid
                phrases={phrases}
                onRetry={actions.loadPhrases}
                onClose={() => setPhrasesOpen(false)}
                onPick={(phrase) => {
                  actions.showPhrase(phrase);
                  setPhrasesOpen(false);
                }}
              />
            ) : reviewing ? (
              <Review phase={phase} model={model} />
            ) : reply?.status === "ready" && reply.gloss ? (
              <ClipPlayer gloss={reply.gloss} onClose={actions.dismissReply} />
            ) : (
              <section className="flex flex-col gap-4 text-ink">
                <p className="text-2xl font-semibold">{reply?.transcript}</p>
                <Notice>{t.reply.glossFailed}</Notice>
                <div className="flex justify-center">
                  <IconButton icon={<X className="size-7" />} label={t.reply.close} onClick={actions.dismissReply} />
                </div>
              </section>
            )}
          </Sheet>
        )}
      </AnimatePresence>
    </div>
  );
}

function statusLabel(phase: DeafPhase, t: ReturnType<typeof useT>): string {
  if (phase.kind === "camera") return t.camera.starting;
  if (phase.kind === "connecting") return t.conversation.connecting;
  if (phase.kind === "waiting_worker") return t.signing.waitingWorker;
  return t.signing.reading;
}

/** The camera-app shutter: a white ring around a record-red core that morphs into a stop square. */
function Shutter({
  recording,
  disabled,
  startedAt,
  invite,
  label,
  onClick,
}: {
  recording: boolean;
  disabled: boolean;
  startedAt: number | null;
  invite: boolean;

  label: string;
  onClick(): void;
}) {
  const progress = useProgress(startedAt, TIMING.maxRecordingMs);
  return (
    <button type="button" onClick={onClick} disabled={disabled} className="group flex flex-col items-center gap-2 disabled:opacity-40">
      <span aria-hidden className="relative grid size-[92px] place-items-center rounded-full ring-[5px] ring-white transition-transform duration-150 ease-out group-active:scale-95">
        {invite && !recording && !disabled && (
          // Pulse rings: the one action on this screen calls the eye, without a word.
          <>
            <span className="pulse-ring absolute inset-0 rounded-full ring-2 ring-white/70" />
            <span className="pulse-ring absolute inset-0 rounded-full ring-2 ring-white/70 [animation-delay:1.1s]" />
          </>
        )}
        {recording && (
          <svg viewBox="0 0 100 100" className="absolute -inset-[5px] size-[calc(100%+10px)] -rotate-90">
            <circle cx="50" cy="50" r="48" fill="none" stroke="var(--color-signal)" strokeWidth="4" strokeLinecap="round" pathLength={1} strokeDasharray={`${progress} 1`} />
          </svg>
        )}
        <span
          className={cn(
            "bg-signal transition-all duration-200 ease-[cubic-bezier(.2,.8,.2,1)]",
            recording ? "size-9 rounded-xl" : "size-[70px] rounded-full",
          )}
        />
      </span>
      <span className="text-base font-bold text-white [text-shadow:0_1px_8px_rgb(0_0_0/0.6)]">{label}</span>
    </button>
  );
}

function useProgress(startedAt: number | null, totalMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (startedAt === null) return;
    const id = setInterval(() => setNow(Date.now()), 200);
    return () => clearInterval(id);
  }, [startedAt]);
  return startedAt === null ? 0 : Math.min(1, (now - startedAt) / totalMs);
}

function RecordingTimer({ startedAt }: { startedAt: number }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, []);
  const s = Math.max(0, Math.floor((now - startedAt) / 1000));
  return (
    <motion.div
      initial={{ opacity: 0, y: -8, scale: 0.95 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      className="absolute inset-x-0 top-24 flex justify-center"
    >
      <span className="flex h-10 items-center gap-2 rounded-full bg-signal px-4 text-lg font-bold tabular-nums text-on-signal shadow-[0_8px_24px_-10px_rgb(0_0_0/0.6)]">
        <Square aria-hidden className="size-3.5 fill-current" />
        {Math.floor(s / 60)}:{String(s % 60).padStart(2, "0")}
      </span>
    </motion.div>
  );
}

/** Toast Drop: a short notice falls in from the top of the camera, clear of the shutter. */
function ToastDrop({ children }: { children: ReactNode }) {
  return (
    <motion.div
      initial={{ opacity: 0, y: -24 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -16 }}
      transition={{ type: "spring", stiffness: 420, damping: 30 }}
      className="absolute inset-x-5 top-24 z-10 flex justify-center"
    >
      {children}
    </motion.div>
  );
}

function GlassPill({ icon, label, detail, shimmer = false }: { icon: ReactNode; label: string; detail?: string; shimmer?: boolean }) {
  return (
    <div role="status" className="flex max-w-full items-center gap-3 rounded-2xl bg-black/45 px-4 py-2.5 text-base font-semibold text-white ring-1 ring-white/20 backdrop-blur-md">
      <span aria-hidden className="shrink-0">
        {icon}
      </span>
      <span className="min-w-0">
        <span className={cn(shimmer && "text-shimmer")}>{label}</span>
        {detail && <span className="block text-sm font-medium text-white/80">{detail}</span>}
      </span>
    </div>
  );
}

/** A sent message pops a check in the middle of the camera, then the screen hands over. */
function SentBurst({ text }: { text: string }) {
  return (
    <motion.div
      initial={{ opacity: 0 }}
      animate={{ opacity: 1 }}
      exit={{ opacity: 0 }}
      className="absolute inset-0 grid place-items-center bg-black/35"
    >
      <motion.div
        initial={{ scale: 0.7, opacity: 0 }}
        animate={{ scale: 1, opacity: 1 }}
        transition={{ type: "spring", stiffness: 420, damping: 22 }}
        className="flex max-w-[80%] flex-col items-center gap-4 text-center"
      >
        <span aria-hidden className="relative grid size-24 place-items-center rounded-full bg-signal text-on-signal shadow-[0_16px_40px_-14px_rgb(215_53_31/0.9)]">
          <Burst />
          <Check className="size-14" strokeWidth={3} />
        </span>
        <p className="text-xl font-semibold [text-shadow:0_1px_10px_rgb(0_0_0/0.7)]">{text}</p>
      </motion.div>
    </motion.div>
  );
}

/** A working status in the sheet: spinner plus a shimmering line, in the place the buttons will take. */
function StatusLine({ label }: { label: string }) {
  return (
    <p role="status" className="flex h-[92px] items-center justify-center gap-3 text-xl font-semibold text-ink-soft">
      <LoaderCircle aria-hidden className="size-6 animate-spin text-signal motion-reduce:animate-none" />
      <span className="text-shimmer-ink">{label}</span>
    </p>
  );
}

/** Right after Stop: the signs read so far rise into the sheet while the last one is closed. */
function ReadingSheet({ segments }: { segments: Parameters<typeof mergeSegments>[0] }) {
  const t = useT();
  const signs = mergeSegments(segments)?.signs ?? [];
  return (
    <section aria-label={t.signing.reading} className="flex flex-col gap-5">
      <ol className="is-translating -mx-5 flex gap-3 overflow-x-auto px-6 pt-3 pb-2">
        {signs.length > 0
          ? signs.map((s, i) => (
              <motion.li key={`${i}-${s.gloss_id}`} initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ type: "spring", stiffness: 420, damping: 30, delay: Math.min(i, 3) * 0.06 }}>
                <span className="block rounded-[24px] p-1">
                  <SignTile glossId={s.gloss_id} gloss={s.gloss} />
                </span>
              </motion.li>
            ))
          : [0, 1, 2].map((i) => (
              <li key={i} className="p-1">
                <span className="skeleton-shimmer block size-[min(26vw,7rem)] rounded-[20px]" />
              </li>
            ))}
      </ol>
      <StatusLine label={t.signing.reading} />
    </section>
  );
}

/** After Send: each sign is ticked, then the sentence writes itself; a bar shows the hand-over coming. */
function Translated({ text, signs }: { text: string; signs: SentSign[] }) {
  const t = useT();
  const sentenceDelay = 0.25 + Math.min(signs.length, 4) * 0.12;
  return (
    <section role="status" aria-label={t.signing.translated} className="flex flex-col gap-4">
      <p className="text-[15px] font-semibold tracking-wide text-ink-soft">{t.signing.translated}</p>
      <ol className="-mx-5 flex gap-3 overflow-x-auto px-6 pb-1">
        {signs.map((s, i) => (
          <li key={`${i}-${s.glossId}`} className="relative p-1">
            <SignTile glossId={s.glossId} gloss={s.gloss} size="sm" ring="picked" />
            <motion.span
              aria-hidden
              initial={{ scale: 0, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ type: "spring", stiffness: 520, damping: 24, delay: 0.1 + Math.min(i, 4) * 0.12 }}
              className="absolute -end-0.5 -top-0.5 grid size-7 place-items-center rounded-full border-[3px] border-paper bg-signal text-on-signal"
            >
              <Check className="size-3.5" strokeWidth={3.5} />
            </motion.span>
          </li>
        ))}
      </ol>
      <motion.span aria-hidden initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: sentenceDelay - 0.15 }} className="mx-auto text-signal">
        <ArrowDown className="size-7" strokeWidth={2.5} />
      </motion.span>
      <p className="rounded-3xl bg-surface px-5 py-4 text-[26px] leading-snug font-semibold text-ink shadow-card">
        <WordReveal text={text} delay={sentenceDelay} />
      </p>
      <div className="flex items-center gap-3 pt-1">
        <span aria-hidden className="grid size-10 shrink-0 place-items-center rounded-full bg-ink text-paper">
          <Mic className="size-5" />
        </span>
        <span className="text-lg font-semibold text-ink">{t.signing.staffNext}</span>
        <span aria-hidden className="relative h-1.5 flex-1 overflow-hidden rounded-full bg-paper-line">
          <motion.span
            className="absolute inset-y-0 start-0 rounded-full bg-signal"
            initial={{ width: "0%" }}
            animate={{ width: "100%" }}
            transition={{ duration: TIMING.handoffMs / 1000, ease: "linear" }}
          />
        </span>
      </div>
    </section>
  );
}

/** A bottom sheet over the dimmed camera, the way iOS presents a task without leaving the screen. */
function Sheet({ children, onDismiss }: { children: ReactNode; onDismiss?: () => void }) {
  return (
    <>
      <motion.span aria-hidden initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onDismiss} className="absolute inset-0 bg-black/45" />
      <motion.div
        initial={{ y: "100%" }}
        animate={{ y: 0 }}
        exit={{ y: "100%" }}
        transition={{ type: "spring", stiffness: 260, damping: 30 }}
        // Swipe down to close, like iOS: far or fast enough dismisses, otherwise it springs back.
        drag={onDismiss ? "y" : false}
        dragConstraints={{ top: 0, bottom: 0 }}
        dragElastic={{ top: 0, bottom: 0.6 }}
        onDragEnd={(_, info) => {
          if (onDismiss && (info.offset.y > 120 || info.velocity.y > 500)) onDismiss();
        }}
        className="absolute inset-x-0 bottom-0 flex max-h-[84%] flex-col rounded-t-[28px] bg-paper text-ink shadow-dock"
      >
        {onDismiss ? <span aria-hidden className="mx-auto mt-2.5 h-1.5 w-11 shrink-0 rounded-full bg-paper-line" /> : <span aria-hidden className="h-3 shrink-0" />}
        <div tabIndex={0} className="min-h-0 overflow-y-auto px-5 pt-4 pb-[max(1.25rem,env(safe-area-inset-bottom))]">
          {children}
        </div>
      </motion.div>
    </>
  );
}

function Blocked({ phase, onRetryCamera, onPhrases, onEnd }: { phase: DeafPhase; onRetryCamera(): void; onPhrases(): void; onEnd(): void }) {
  const t = useT();
  let icon: ReactNode = <VideoOff className="size-11" strokeWidth={1.75} />;
  let title = "";
  let detail: string | undefined;
  const actions: ReactNode[] = [];
  const phrasesButton = <IconButton key="phrases" tone="signal" size="lg" onDark icon={<MessageSquareText className="size-9" />} label={t.camera.usePhrases} onClick={onPhrases} />;
  switch (phase.kind) {
    case "camera_failed":
      title = t.camera.failed[phase.failure];
      if (phase.failure === "too_slow" && phase.fps) detail = t.camera.tooSlowDetail(phase.fps, CAMERA.minFps);
      actions.push(phrasesButton);
      if (phase.failure !== "no_camera" && phase.failure !== "insecure") {
        actions.push(<IconButton key="retry" tone="glass" size="lg" onDark icon={<RotateCcw className="size-9" />} label={t.camera.retry} onClick={onRetryCamera} />);
      }
      break;
    case "connect_failed":
      icon = <WifiOff className="size-11" strokeWidth={1.75} />;
      title = t.errors.LIVEKIT_FAILED;
      actions.push(<IconButton key="retry" tone="glass" size="lg" onDark icon={<RotateCcw className="size-9" />} label={t.start.retry} onClick={onRetryCamera} />, phrasesButton);
      break;
    case "model_unavailable":
      title = t.signing.workerError.MODEL_LOAD_FAILED;
      actions.push(phrasesButton);
      break;
    case "lost":
      icon = <WifiOff className="size-11" strokeWidth={1.75} />;
      title = t.conversation.lost;
      actions.push(<IconButton key="new" tone="glass" size="lg" onDark icon={<RotateCcw className="size-9" />} label={t.conversation.newConversation} onClick={onEnd} />, phrasesButton);
      break;
  }
  return (
    <div className="absolute inset-0 flex flex-col items-center justify-center gap-6 bg-ink px-8 text-center">
      <span aria-hidden className="grid size-24 place-items-center rounded-full bg-ink-raised text-paper-soft">
        {icon}
      </span>
      <div>
        <p className="text-xl font-semibold">{title}</p>
        {detail && <p className="mt-1 text-base text-paper-soft">{detail}</p>}
      </div>
      <div className="flex gap-8">{actions}</div>
    </div>
  );
}

function Review({ phase, model }: { phase: Extract<DeafPhase, { kind: "review" | "sending" }>; model: ConversationModel }) {
  const t = useT();
  const sending = phase.kind === "sending";
  // While a sign's alternatives are open, the person is choosing, not sending: the actions step aside.
  const [choosing, setChoosing] = useState(false);
  return (
    <section aria-label={t.signing.reviewTitle} className="flex flex-col gap-5">
      <div className={cn(sending && "is-translating")}>
        <ChipBar
          recognition={phase.recognition}
          picks={phase.picks}
          disabled={sending}
          onPick={(index, glossId) => model.dispatch({ type: "pick", index, glossId })}
          onOpenChange={setChoosing}
        />
      </div>
      {phase.kind === "review" && phase.sendFailed && (
        <Notice kind="alert" className="shake">
          {t.errors.NETWORK}
        </Notice>
      )}
      {sending ? (
        <StatusLine label={t.signing.translating} />
      ) : (
        <div hidden={choosing} className="flex items-start justify-center gap-12 pt-1">
          <IconButton icon={<RotateCcw className="size-9" strokeWidth={2.5} />} label={t.signing.redo} onClick={model.actions.redo} size="lg" />
          <IconButton icon={<Check className="size-11" strokeWidth={3} />} label={t.signing.send} onClick={model.actions.send} tone="signal" size="lg" />
        </div>
      )}
    </section>
  );
}

"use client";

import { Check, Hand, LoaderCircle, MessageSquareText, RotateCcw, Square, SunDim, VideoOff, WifiOff, X } from "lucide-react";
import { Burst } from "@/components/motion/effects";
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
import { CAN_RECORD, type DeafPhase } from "./deaf-state";
import { PhraseGrid } from "./phrase-grid";
import { SignRhythm } from "./sign-rhythm";
import type { ConversationModel } from "./use-conversation";

/*
  The deaf person's turn is a camera app: the live image fills the screen and one shutter does the
  work (record, then stop). Checking the signs, watching the reply and choosing a phrase slide up as a
  sheet over the dimmed camera. They may not read, so every state is the camera, an icon or a sign clip;
  words are small captions for people who read.
*/

const BLOCKED = new Set<DeafPhase["kind"]>(["camera_failed", "connect_failed", "model_unavailable", "lost"]);
const BUSY = new Set<DeafPhase["kind"]>(["camera", "connecting", "waiting_worker", "reading"]);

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
  const showingReply = reply !== null && reply.status !== "glossing" && CAN_RECORD.has(phase.kind);
  const sheetOpen = phrasesOpen || reviewing || showingReply;
  const blocked = BLOCKED.has(basePhase.kind);
  const recording = phase.kind === "recording";
  // Pulse rings invite a first-time user to the shutter, then stay out of the way.
  const [hasRecorded, setHasRecorded] = useState(false);
  // Before every recording: the rhythm notice and a countdown, then recording starts on its own.
  const [primingAt, setPrimingAt] = useState<number | null>(null);
  const priming = primingAt !== null && CAN_RECORD.has(phase.kind) && !sheetOpen;
  const countdown = useCountdown(priming ? primingAt : null, TIMING.recordCoachMs);

  useEffect(() => {
    if (primingAt === null) return;
    // Anything that takes the shutter away (lost connection, a sheet) cancels the countdown instead.
    const canPrime = CAN_RECORD.has(phase.kind) && !sheetOpen;
    const wait = canPrime ? Math.max(0, primingAt + TIMING.recordCoachMs - Date.now()) : 0;
    const id = setTimeout(() => {
      setPrimingAt(null);
      if (canPrime) actions.recordStart();
    }, wait);
    return () => clearTimeout(id);
  }, [primingAt, phase.kind, sheetOpen, actions]);

  const startNow = () => {
    setPrimingAt(null);
    actions.recordStart();
  };

  return (
    <div className="relative h-full min-h-0 overflow-hidden bg-ink text-white">
      <CameraStage videoRef={videoRef} phase={basePhase.kind} guide={phase.kind === "ready" && !sheetOpen && !priming} />

      {/* Scrims keep the floating controls readable over any background. */}
      <span aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-36 bg-gradient-to-b from-black/60 to-transparent" />
      <span aria-hidden className="pointer-events-none absolute inset-x-0 bottom-0 h-72 bg-gradient-to-t from-black/80 via-black/40 to-transparent" />

      {recording && <RecordingTimer startedAt={phase.startedAt} />}
      {/* While recording, the rhythm keeps running quietly under the timer as a reminder. */}
      {recording && <SignRhythm size="sm" className="absolute inset-x-0 top-[8.75rem]" />}

      <AnimatePresence>
        {priming && (
          <div key="coach" className="absolute inset-0 grid place-items-center px-5 pb-44">
            <motion.section
              role="status"
              aria-label={t.signing.coachTitle}
              initial={{ opacity: 0, y: 16, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, scale: 0.96 }}
              transition={{ duration: 0.25, ease: [0.05, 0.7, 0.1, 1] }}
              className="relative flex w-full max-w-sm flex-col items-center gap-5 rounded-[28px] bg-black/60 px-5 pt-7 pb-6 text-center ring-1 ring-white/15 backdrop-blur-xl"
            >
              <button
                type="button"
                onClick={() => setPrimingAt(null)}
                aria-label={t.signing.cancelRecord}
                className="absolute end-2 top-2 grid size-12 place-items-center rounded-full text-white/80 transition-transform active:scale-95"
              >
                <X aria-hidden className="size-6" strokeWidth={2.5} />
              </button>
              <SignRhythm size="lg" />
              <p className="text-[22px] leading-snug font-bold text-white">{t.signing.coachTitle}</p>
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

      {BUSY.has(phase.kind) && (
        <div className="absolute inset-0 grid place-items-center">
          <GlassPill icon={<LoaderCircle className="size-6 animate-spin motion-reduce:animate-none" />} label={statusLabel(phase, t)} shimmer />
        </div>
      )}

      <AnimatePresence>{phase.kind === "sent" && <SentBurst key="sent" text={phase.text} />}</AnimatePresence>

      {blocked && <Blocked phase={basePhase} onRetryCamera={actions.retryCamera} onPhrases={() => setPhrasesOpen(true)} onEnd={onEnd} />}

      {!blocked && !sheetOpen && (
        <div className="absolute inset-x-0 bottom-0 flex flex-col items-center gap-5 px-5 pb-[max(1.5rem,env(safe-area-inset-bottom))]">
          {recording && <PartialChips signs={[...phase.segments.flatMap((s) => s.signs), ...(phase.partial?.signs ?? [])]} />}
          {phase.kind === "ready" && !priming && <GlassPill icon={<Hand className="size-5 text-[#ff8a7a]" />} label={t.signing.ready} />}

          <div className="grid w-full grid-cols-[1fr_auto_1fr] items-end">
            <div className="justify-self-start">
              {!recording && !priming && <IconButton tone="glass" onDark icon={<MessageSquareText className="size-7" />} label={t.phrases.open} onClick={() => setPhrasesOpen(true)} />}
            </div>
            <Shutter
              recording={recording}
              disabled={!recording && !CAN_RECORD.has(phase.kind)}
              startedAt={recording ? phase.startedAt : null}
              invite={!hasRecorded}
              count={priming ? countdown : null}
              label={recording ? t.signing.stop : priming ? t.signing.startNow : t.signing.record}
              onClick={
                recording
                  ? actions.recordStop
                  : priming
                    ? startNow
                    : () => {
                        setHasRecorded(true);
                        setPrimingAt(Date.now());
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
            {phrasesOpen ? (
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
  count,
  label,
  onClick,
}: {
  recording: boolean;
  disabled: boolean;
  startedAt: number | null;
  invite: boolean;
  /** Seconds left before recording starts on its own; shown inside the shutter. */
  count: number | null;
  label: string;
  onClick(): void;
}) {
  const progress = useProgress(startedAt, TIMING.maxRecordingMs);
  return (
    <button type="button" onClick={onClick} disabled={disabled} className="group flex flex-col items-center gap-2 disabled:opacity-40">
      <span aria-hidden className="relative grid size-[92px] place-items-center rounded-full ring-[5px] ring-white transition-transform duration-150 ease-out group-active:scale-95">
        {invite && count === null && !recording && !disabled && (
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
            "grid place-items-center",
          )}
        >
          {count !== null && (
            <motion.span key={count} initial={{ scale: 1.5, opacity: 0 }} animate={{ scale: 1, opacity: 1 }} className="text-4xl font-black tabular-nums text-on-signal">
              {count}
            </motion.span>
          )}
        </span>
      </span>
      <span className="text-base font-bold text-white [text-shadow:0_1px_8px_rgb(0_0_0/0.6)]">{label}</span>
    </button>
  );
}

function useCountdown(startedAt: number | null, totalMs: number): number {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (startedAt === null) return;
    const id = setInterval(() => setNow(Date.now()), 100);
    return () => clearInterval(id);
  }, [startedAt]);
  if (startedAt === null) return 0;
  return Math.max(1, Math.ceil((startedAt + totalMs - Math.max(now, startedAt)) / 1000));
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
      <ChipBar
        recognition={phase.recognition}
        picks={phase.picks}
        disabled={sending}
        onPick={(index, glossId) => model.dispatch({ type: "pick", index, glossId })}
        onOpenChange={setChoosing}
      />
      {phase.kind === "review" && phase.sendFailed && (
        <Notice kind="alert" className="shake">
          {t.errors.NETWORK}
        </Notice>
      )}
      <div hidden={choosing} className="flex items-start justify-center gap-12 pt-1">
        <IconButton icon={<RotateCcw className="size-9" strokeWidth={2.5} />} label={t.signing.redo} onClick={model.actions.redo} size="lg" disabled={sending} />
        <IconButton
          icon={sending ? <LoaderCircle className="size-10 animate-spin motion-reduce:animate-none" /> : <Check className="size-11" strokeWidth={3} />}
          label={sending ? t.signing.sending : t.signing.send}
          onClick={model.actions.send}
          tone="signal"
          size="lg"
          disabled={sending}
        />
      </div>
    </section>
  );
}

"use client";

import { Check, Hand, LoaderCircle, MessageSquareText, RotateCcw, Square, VideoOff, WifiOff, X } from "lucide-react";
import { useEffect, useState, type ReactNode, type RefObject } from "react";
import { IconButton } from "@/components/ui/icon-button";
import { Notice } from "@/components/ui/notice";
import { useT } from "@/lib/i18n/provider";
import { CAMERA } from "@/lib/settings";
import { cn } from "@/lib/utils";
import { CameraStage } from "./camera-stage";
import { ChipBar, PartialChips } from "./chip-bar";
import { ClipPlayer } from "./clip-player";
import { CAN_RECORD, type DeafPhase } from "./deaf-state";
import { PhraseGrid } from "./phrase-grid";
import type { ConversationModel } from "./use-conversation";

/*
  The deaf person's turn. They may not read, so every step is carried by the camera, a large icon button
  or a sign clip: Record, sign, Stop, check the signs, send. Words under the icons are a small extra for
  people who read, never required.
*/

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
  const reviewing = phase.kind === "review" || phase.kind === "sending";
  const showingReply = reply !== null && reply.status !== "glossing" && CAN_RECORD.has(phase.kind);
  // A confirmation shown over a failed camera must not bring back the (stopped) camera view.
  const cameraPhase = phase.kind === "sent" ? phase.after.kind : phase.kind;
  // When there is something to look at or choose, the camera steps back to a thumbnail.
  const compact = phrasesOpen || reviewing || cameraPhase === "camera_failed" || showingReply;

  let content: ReactNode;
  if (phrasesOpen) {
    content = (
      <PhraseGrid
        phrases={phrases}
        onRetry={actions.loadPhrases}
        onClose={() => setPhrasesOpen(false)}
        onPick={(phrase) => {
          actions.showPhrase(phrase);
          setPhrasesOpen(false);
        }}
      />
    );
  } else if (reviewing) {
    content = <Review phase={phase} model={model} />;
  } else if (showingReply && reply) {
    content =
      reply.status === "ready" && reply.gloss ? (
        <ClipPlayer gloss={reply.gloss} onClose={actions.dismissReply} />
      ) : (
        <section className="flex flex-col gap-3">
          <p className="text-2xl font-medium">{reply.transcript}</p>
          <Notice>{t.reply.glossFailed}</Notice>
          <IconButton icon={<X className="size-8" />} label={t.reply.close} onClick={actions.dismissReply} />
        </section>
      );
  } else {
    content = <Status phase={phase} onRetryCamera={actions.retryCamera} onPhrases={() => setPhrasesOpen(true)} onEnd={onEnd} />;
  }

  const showRecordBar = !phrasesOpen && !reviewing && !showingReply && (CAN_RECORD.has(cameraPhase) || phase.kind === "recording");

  return (
    <div
      className={cn(
        "grid h-full min-h-0 grid-cols-[auto_minmax(0,1fr)] gap-3 p-4",
        compact ? "grid-rows-[auto_minmax(0,1fr)_auto]" : "grid-rows-[minmax(0,1fr)_auto_auto]",
      )}
    >
      {/* Always the same element, only resized: remounting the video would drop the live camera stream. */}
      <div className={cn("flex min-h-0", compact ? "h-20 w-[3.75rem]" : "col-span-2")}>
        <CameraStage videoRef={videoRef} phase={cameraPhase === "camera_failed" ? cameraPhase : phase.kind} fill={!compact} />
      </div>

      {compact && <div />}

      <div
        aria-live="polite"
        // Focusable so a keyboard user can scroll long content on a small screen.
        tabIndex={0}
        className={cn("col-span-2 flex min-h-0 flex-col gap-4 overflow-y-auto [&>*]:shrink-0", compact && "pb-2")}
      >
        {quality && !compact && (
          <Notice kind="alert" className="text-sm">
            {t.signing.quality[quality.reason]}
            {quality.reason === "low_fps" && quality.fps !== undefined && (
              <span className="block text-ink-soft">{t.camera.tooSlowDetail(quality.fps, CAMERA.minFps)}</span>
            )}
          </Notice>
        )}
        {content}
      </div>

      {showRecordBar && (
        <div className="col-span-2 grid grid-cols-[1fr_auto_1fr] items-end gap-3">
          <span />
          {phase.kind === "recording" ? (
            <StopButton startedAt={phase.startedAt} label={t.signing.stop} onClick={actions.recordStop} />
          ) : (
            <RecordButton label={t.signing.record} onClick={actions.recordStart} />
          )}
          <span className="justify-self-end">
            {phase.kind !== "recording" && (
              <IconButton icon={<MessageSquareText className="size-8" />} label={t.phrases.open} onClick={() => setPhrasesOpen(true)} />
            )}
          </span>
        </div>
      )}
    </div>
  );
}

/** The one big action of the deaf person's turn: a record dot, recognisable without reading. */
function RecordButton({ label, onClick }: { label: string; onClick(): void }) {
  return (
    <button type="button" onClick={onClick} className="group flex flex-col items-center gap-1.5">
      <span aria-hidden className="grid size-24 place-items-center rounded-full border-[5px] border-ink bg-paper transition-transform duration-150 group-active:scale-95">
        <span className="size-14 rounded-full bg-signal" />
      </span>
      <span className="text-base font-semibold">{label}</span>
    </button>
  );
}

function StopButton({ startedAt, label, onClick }: { startedAt: number; label: string; onClick(): void }) {
  const seconds = useElapsed(startedAt);
  return (
    <button type="button" onClick={onClick} className="group flex flex-col items-center gap-1.5">
      <span aria-hidden className="live-ring grid size-24 place-items-center rounded-full bg-signal text-on-signal transition-transform duration-150 group-active:scale-95">
        <Square className="size-10 fill-current" />
      </span>
      <span className="text-base font-semibold tabular-nums">
        {label} · {seconds}
      </span>
    </button>
  );
}

function useElapsed(startedAt: number): string {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const id = setInterval(() => setNow(Date.now()), 500);
    return () => clearInterval(id);
  }, []);
  const s = Math.max(0, Math.floor((now - startedAt) / 1000));
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
}

function Status({
  phase,
  onRetryCamera,
  onPhrases,
  onEnd,
}: {
  phase: DeafPhase;
  onRetryCamera(): void;
  onPhrases(): void;
  onEnd(): void;
}) {
  const t = useT();
  switch (phase.kind) {
    case "camera":
      return <Line icon={<Spinner />} label={t.camera.starting} />;
    case "connecting":
      return <Line icon={<Spinner />} label={t.conversation.connecting} />;
    case "waiting_worker":
      return <Line icon={<Spinner />} label={t.signing.waitingWorker} />;
    case "reading":
      return <Line icon={<Spinner />} label={t.signing.reading} />;
    case "ready":
      return <Line icon={<Hand className="size-10 text-signal" strokeWidth={2} />} label={t.signing.ready} />;
    case "recording":
      return <PartialChips signs={[...phase.segments.flatMap((s) => s.signs), ...(phase.partial?.signs ?? [])]} />;
    case "sent":
      return (
        <Line
          icon={
            <span className="grid size-14 place-items-center rounded-full bg-signal text-on-signal">
              <Check className="size-9" strokeWidth={3} />
            </span>
          }
          label={phase.text}
        />
      );
    case "nothing":
    case "worker_error":
      return <Line icon={<RotateCcw className="size-10" strokeWidth={2.25} />} label={phase.kind === "nothing" ? t.signing.nothingRecognized : t.signing.workerError[phase.code]} />;
    case "camera_failed":
      return (
        <div className="flex flex-col gap-4">
          <Line icon={<VideoOff className="size-12" strokeWidth={2} />} label={t.camera.failed[phase.failure]} />
          {phase.failure === "too_slow" && phase.fps !== undefined && phase.fps > 0 && (
            <p className="text-base text-ink-soft">{t.camera.tooSlowDetail(phase.fps, CAMERA.minFps)}</p>
          )}
          <div className="flex gap-6">
            <IconButton icon={<MessageSquareText className="size-9" />} label={t.camera.usePhrases} onClick={onPhrases} tone="signal" size="lg" />
            {phase.failure !== "no_camera" && phase.failure !== "insecure" && (
              <IconButton icon={<RotateCcw className="size-9" />} label={t.camera.retry} onClick={onRetryCamera} size="lg" />
            )}
          </div>
        </div>
      );
    case "connect_failed":
      return (
        <div className="flex flex-col gap-4">
          <Line icon={<WifiOff className="size-12" strokeWidth={2} />} label={t.errors.LIVEKIT_FAILED} />
          <IconButton icon={<RotateCcw className="size-9" />} label={t.start.retry} onClick={onRetryCamera} size="lg" />
        </div>
      );
    case "model_unavailable":
      return (
        <div className="flex flex-col gap-4">
          <Line icon={<VideoOff className="size-12" strokeWidth={2} />} label={t.signing.workerError.MODEL_LOAD_FAILED} />
          <IconButton icon={<MessageSquareText className="size-9" />} label={t.camera.usePhrases} onClick={onPhrases} tone="signal" size="lg" />
        </div>
      );
    case "lost":
      return (
        <div className="flex flex-col gap-4">
          <Line icon={<WifiOff className="size-12" strokeWidth={2} />} label={t.conversation.lost} />
          <IconButton icon={<RotateCcw className="size-9" />} label={t.conversation.newConversation} onClick={onEnd} tone="solid" size="lg" />
        </div>
      );
    case "review":
    case "sending":
      return null;
  }
}

function Review({ phase, model }: { phase: Extract<DeafPhase, { kind: "review" | "sending" }>; model: ConversationModel }) {
  const t = useT();
  const sending = phase.kind === "sending";
  // While a sign's alternatives are open, the person is choosing, not sending: the actions step aside.
  const [choosing, setChoosing] = useState(false);
  return (
    <section aria-label={t.signing.reviewTitle} className="flex min-h-full flex-col gap-4">
      <ChipBar
        recognition={phase.recognition}
        picks={phase.picks}
        disabled={sending}
        onPick={(index, glossId) => model.dispatch({ type: "pick", index, glossId })}
        onOpenChange={setChoosing}
      />
      {phase.kind === "review" && phase.sendFailed && <Notice kind="alert">{t.errors.NETWORK}</Notice>}
      {/* Sticky so the two answers are always on screen: a check to send, a circle-arrow to record again. */}
      <div hidden={choosing} className="texture-paper sticky bottom-0 mt-auto flex items-start justify-center gap-10 pt-3 pb-1">
        <IconButton
          icon={sending ? <LoaderCircle className="size-10 animate-spin motion-reduce:animate-none" /> : <Check className="size-11" strokeWidth={3} />}
          label={sending ? t.signing.sending : t.signing.send}
          onClick={model.actions.send}
          tone="signal"
          size="lg"
          disabled={sending}
        />
        <IconButton icon={<RotateCcw className="size-10" strokeWidth={2.5} />} label={t.signing.redo} onClick={model.actions.redo} size="lg" disabled={sending} />
      </div>
    </section>
  );
}

function Line({ icon, label }: { icon: ReactNode; label: string }) {
  return (
    <div className="flex items-center gap-4">
      <span aria-hidden className="shrink-0">
        {icon}
      </span>
      <p className="text-lg text-ink-soft">{label}</p>
    </div>
  );
}

function Spinner() {
  return <LoaderCircle className="size-12 animate-spin motion-reduce:animate-none" strokeWidth={2} />;
}

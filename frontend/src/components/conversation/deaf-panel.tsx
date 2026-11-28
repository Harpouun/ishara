"use client";

import { Check, Hand, LoaderCircle, MessageSquareText, RotateCcw, Send, Video } from "lucide-react";
import { useState, type ReactNode, type RefObject } from "react";
import { Button } from "@/components/ui/button";
import { Notice } from "@/components/ui/notice";
import { useT } from "@/lib/i18n/provider";
import { CAMERA, MOCK_MODE } from "@/lib/settings";
import { cn } from "@/lib/utils";
import { CameraStage } from "./camera-stage";
import { ChipBar, PartialChips } from "./chip-bar";
import { ClipPlayer } from "./clip-player";
import type { DeafPhase } from "./deaf-state";
import { PhraseGrid } from "./phrase-grid";
import type { ConversationModel } from "./use-conversation";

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
  const { deaf, reply, mic, phrases, actions } = model;
  const { phase, quality } = deaf;
  const agentBusy = mic.kind === "recording" ? t.reply.agentSpeaking : mic.kind === "processing" || reply?.status === "glossing" ? t.reply.agentWriting : null;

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
  } else if (phase.kind === "review" || phase.kind === "sending") {
    content = <Review phase={phase} model={model} />;
  } else if (reply && reply.status !== "glossing" && phase.kind !== "signing" && phase.kind !== "reading") {
    content =
      reply.status === "ready" && reply.gloss ? (
        <ClipPlayer gloss={reply.gloss} onClose={actions.dismissReply} />
      ) : (
        <section className="flex flex-col gap-3">
          <h3 className="text-lg font-semibold">{t.reply.title}</h3>
          <p className="text-2xl font-medium">{reply.transcript}</p>
          <Notice>{t.reply.glossFailed}</Notice>
          <Button variant="outline" className="self-start" onClick={actions.dismissReply}>
            {t.reply.close}
          </Button>
        </section>
      );
  } else {
    content = <Status phase={phase} onRetryCamera={actions.retryCamera} onPhrases={() => setPhrasesOpen(true)} onEnd={onEnd} />;
  }

  const reviewing = phase.kind === "review" || phase.kind === "sending";
  const showingReply = reply !== null && reply.status !== "glossing" && phase.kind !== "signing" && phase.kind !== "reading";
  // When there is something to read or choose, the camera steps back to a thumbnail on small screens.
  const compact =
    phrasesOpen || reviewing || phase.kind === "camera_failed" || (reply !== null && reply.status !== "glossing");

  return (
    <div className="@container/deaf h-full min-h-0">
    <div
      className={cn(
        "grid h-full min-h-0 gap-4 p-4 @2xl/deaf:gap-6 @2xl/deaf:p-6",
        compact
          ? "grid-cols-[4.5rem_minmax(0,1fr)] @2xl/deaf:grid-cols-[minmax(8rem,28%)_minmax(0,1fr)]"
          : // Phones: the camera takes the whole upper part, because seeing your hands in frame is the main task.
            "grid-cols-1 grid-rows-[minmax(0,1fr)_auto] @2xl/deaf:grid-cols-[minmax(7rem,36%)_minmax(0,1fr)] @2xl/deaf:grid-rows-1",
      )}
    >
      <div className="flex min-h-0 flex-col gap-3">
        <CameraStage videoRef={videoRef} phase={phase.kind} fill={!compact} />
        {quality && phase.kind !== "camera_failed" && (
          <Notice kind="alert" className="text-sm">
            {t.signing.quality[quality.reason]}
            {quality.reason === "low_fps" && quality.fps !== undefined && (
              <span className="block text-ink-soft">{t.camera.tooSlowDetail(quality.fps, CAMERA.targetFps)}</span>
            )}
          </Notice>
        )}
      </div>

      <div className="flex min-h-0 flex-col gap-3">
        <div aria-live="polite" tabIndex={0} className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto pb-3 [&>*]:shrink-0">
          {content}
        </div>
        {agentBusy && !phrasesOpen && (
          <p className="flex items-center gap-2 text-lg text-ink-soft" role="status">
            <MessageSquareText aria-hidden className="size-5" />
            {agentBusy}
          </p>
        )}
        {!phrasesOpen && !reviewing && !showingReply && (
          <div className="flex flex-wrap gap-2">
            <Button variant="outline" size="lg" onClick={() => setPhrasesOpen(true)}>
              <MessageSquareText aria-hidden className="size-5" />
              {t.phrases.open}
            </Button>
            {MOCK_MODE && canSign(phase) && (
              <Button variant="ghost" size="lg" onClick={actions.simulateSigning} className="underline underline-offset-4">
                {t.signing.sample}
              </Button>
            )}
          </div>
        )}
      </div>
    </div>
    </div>
  );
}

const canSign = (phase: DeafPhase) => ["ready", "nothing", "worker_error", "sent"].includes(phase.kind);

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
      return <Line icon={<Spinner />} title={t.camera.starting} />;
    case "camera_failed":
      return (
        <div className="flex flex-col gap-3">
          <Line icon={<Video aria-hidden className="size-8" />} title={t.camera.failed[phase.failure]} />
          {phase.failure === "too_slow" && phase.fps !== undefined && phase.fps > 0 && (
            <p className="text-lg text-ink-soft">{t.camera.tooSlowDetail(phase.fps, CAMERA.targetFps)}</p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button variant="signal" size="lg" onClick={onPhrases}>
              {t.camera.usePhrases}
            </Button>
            {phase.failure !== "no_camera" && phase.failure !== "insecure" && (
              <Button variant="outline" size="lg" onClick={onRetryCamera}>
                <RotateCcw aria-hidden className="size-5" />
                {t.camera.retry}
              </Button>
            )}
          </div>
        </div>
      );
    case "connecting":
      return <Line icon={<Spinner />} title={t.conversation.connecting} />;
    case "connect_failed":
      return (
        <div className="flex flex-col gap-3">
          <Line title={t.errors.LIVEKIT_FAILED} />
          <Button variant="outline" size="lg" className="self-start" onClick={onRetryCamera}>
            <RotateCcw aria-hidden className="size-5" />
            {t.start.retry}
          </Button>
        </div>
      );
    case "waiting_worker":
      return <Line icon={<Spinner />} title={t.signing.waitingWorker} />;
    case "ready":
      return <Line icon={<Hand aria-hidden className="size-9 text-signal" strokeWidth={2} />} title={t.signing.ready} hint={t.signing.readyHint} big />;
    case "signing":
      return (
        <div className="flex flex-col gap-3">
          <Line icon={<Hand aria-hidden className="size-9 text-signal" strokeWidth={2} />} title={t.signing.active} hint={t.signing.activeHint} big />
          {phase.partial && <PartialChips recognition={phase.partial} />}
        </div>
      );
    case "reading":
      return <Line icon={<Spinner />} title={t.signing.reading} big />;
    case "sent":
      return (
        <div className="flex flex-col gap-2">
          <Line icon={<Check aria-hidden className="size-9" strokeWidth={2.5} />} title={t.signing.sent} big />
          <p className="text-2xl">{phase.text}</p>
        </div>
      );
    case "nothing":
      return <Line title={t.signing.nothingRecognized} />;
    case "worker_error":
      return <Line title={t.signing.workerError[phase.code]} />;
    case "model_unavailable":
      return (
        <div className="flex flex-col gap-3">
          <Line title={t.signing.workerError.MODEL_LOAD_FAILED} />
          <Button variant="signal" size="lg" className="self-start" onClick={onPhrases}>
            {t.camera.usePhrases}
          </Button>
        </div>
      );
    case "lost":
      return (
        <div className="flex flex-col gap-3">
          <Line title={t.conversation.lost} />
          <Button variant="solid" size="lg" className="self-start" onClick={onEnd}>
            {t.conversation.newConversation}
          </Button>
        </div>
      );
    case "review":
    case "sending":
      return null;
  }
}

function Review({ phase, model }: { phase: Extract<DeafPhase, { kind: "review" | "sending" }>; model: ConversationModel }) {
  const t = useT();
  // While a word's alternatives are open, the person is choosing, not sending: the actions step aside.
  const [choosing, setChoosing] = useState(false);
  const sending = phase.kind === "sending";
  const hasFalseStart = phase.recognition.removed.some((r) => r.reason === "false_start");
  return (
    <section aria-labelledby="review-title" className="flex min-h-full flex-col gap-4">
      <div>
        <h3 id="review-title" className="text-display mb-3 font-semibold">
          {t.signing.reviewTitle}
        </h3>
        <p className="mt-1 text-lg text-ink-soft">{t.signing.reviewHint}</p>
      </div>
      <ChipBar
        recognition={phase.recognition}
        picks={phase.picks}
        disabled={sending}
        onPick={(index, glossId) => model.dispatch({ type: "pick", index, glossId })}
        onOpenChange={setChoosing}
      />
      {hasFalseStart && <p className="text-base text-ink-soft">{t.signing.removedFalseStart}</p>}
      {phase.kind === "review" && phase.sendFailed && <Notice kind="alert">{t.errors.NETWORK}</Notice>}
      {/* Sticky so Send is always on screen, however many chips there are. */}
      <div hidden={choosing} className="texture-paper sticky bottom-0 mt-auto flex flex-wrap gap-2 pt-3 pb-1">
        <Button variant="signal" size="xl" disabled={sending} onClick={model.actions.send} className="flex-1 sm:flex-none">
          {sending ? <Spinner /> : <Send aria-hidden className="size-6 rtl:-scale-x-100" strokeWidth={2.25} />}
          {sending ? t.signing.sending : t.signing.send}
        </Button>
        <Button variant="outline" size="xl" disabled={sending} onClick={model.actions.redo} className="flex-1 sm:flex-none">
          <RotateCcw aria-hidden className="size-6" />
          {t.signing.redo}
        </Button>
      </div>
    </section>
  );
}

function Line({ icon, title, hint, big = false }: { icon?: ReactNode; title: string; hint?: string; big?: boolean }) {
  return (
    <div className="flex items-start gap-3">
      {icon && <span className="mt-1 shrink-0">{icon}</span>}
      <div>
        <p className={big ? "text-display font-semibold" : "text-2xl font-medium"}>{title}</p>
        {hint && <p className="mt-1 text-lg text-ink-soft">{hint}</p>}
      </div>
    </div>
  );
}

function Spinner() {
  return <LoaderCircle aria-hidden className="size-7 animate-spin motion-reduce:animate-none" />;
}

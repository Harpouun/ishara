"use client";

import { useCallback, useEffect, useReducer, useRef, useState, type RefObject } from "react";
import {
  api,
  asApiError,
  type ApiError,
  type GlossResponse,
  type OutputLang,
  type Phrase,
  type SpeechLang,
} from "@/lib/api";
import { vibrate } from "@/lib/feedback";
import { LANG_META, type Lang } from "@/lib/i18n/languages";
import type { MicFailure } from "@/lib/i18n/messages";
import { createWorkerLink, type WorkerLink } from "@/lib/livekit/link";
import { startCamera, stopStream } from "@/lib/media/camera";
import { RecorderError, startRecording, type Recording } from "@/lib/media/recorder";
import { LIMITS, MOCK_MODE, TIMING } from "@/lib/settings";
import type { Conversation } from "@/lib/state/app-state";
import { CAN_RECORD, confirmedRecognition, deafReducer, initialDeafState, type SentSign } from "./deaf-state";

export type HearingMessage =
  | { kind: "translation"; text: string; uncertain: string[] }
  | { kind: "glosses"; glosses: string[] }
  | { kind: "phrase"; text: string };

export type Voice = "idle" | "loading" | "playing" | "unavailable";

export type Mic =
  | { kind: "idle" }
  /** Waiting for getUserMedia, which can sit on the browser's permission prompt for a long time. */
  | { kind: "starting" }
  | { kind: "recording"; startedAt: number }
  | { kind: "processing" }
  | { kind: "failed"; failure: MicFailure }
  | { kind: "api_failed"; error: ApiError };

export interface Reply {
  transcript: string;
  status: "glossing" | "ready" | "failed";
  gloss: GlossResponse | null;
}

export type Phrases = { kind: "loading" } | { kind: "ready"; phrases: Phrase[] } | { kind: "failed" };

/** One turn of the conversation, shown as a bubble on the staff screen. Memory only, never stored. */
export interface ThreadItem {
  id: number;
  from: "deaf" | "staff";
  kind: "translation" | "phrase" | "glosses" | "reply";
  text: string;
  uncertain: string[];
  /** The confirmed signs a deaf turn was translated from, in signing order; empty for phrases and replies. */
  signs: SentSign[];
}

/** Whose turn the screen is showing: the deaf person recording, or the staff member reading and replying. */
export type View = "deaf" | "hearing";

export function useConversation(conversation: Conversation, uiLang: Lang, videoRef: RefObject<HTMLVideoElement | null>) {
  const { session, context, outputLang } = conversation;
  const [deaf, dispatch] = useReducer(deafReducer, initialDeafState);
  const [message, setMessage] = useState<HearingMessage | null>(null);
  const [voice, setVoice] = useState<Voice>("idle");
  const [mic, setMic] = useState<Mic>({ kind: "idle" });
  const [reply, setReply] = useState<Reply | null>(null);
  const [phrases, setPhrases] = useState<Phrases>({ kind: "loading" });
  const [expired, setExpired] = useState(false);
  const [speechLang, setSpeechLang] = useState<SpeechLang>(LANG_META[outputLang].speech);
  const [cameraAttempt, setCameraAttempt] = useState(0);
  const [view, setView] = useState<View>("deaf");
  const [thread, setThread] = useState<ThreadItem[]>([]);
  const nextId = useRef(0);
  const pushTurn = useCallback((item: Omit<ThreadItem, "id">) => {
    nextId.current += 1;
    const id = nextId.current;
    setThread((items) => [...items, { ...item, id }]);
  }, []);

  const linkRef = useRef<WorkerLink | null>(null);
  const recordingRef = useRef<Recording | null>(null);
  const startingRef = useRef(false);
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const handoffRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  // Camera, then LiveKit. Re-runs when the person asks to retry the camera.
  useEffect(() => {
    let cancelled = false;
    let stream: MediaStream | null = null;
    const link = createWorkerLink(session, {
      onMessage(m) {
        dispatch({ type: "worker", message: m });
      },
      onLost: () => dispatch({ type: "lost" }),
    });
    linkRef.current = link;

    const attach = async (s: MediaStream) => {
      const video = videoRef.current;
      if (!video) throw new Error("camera preview is not mounted");
      video.srcObject = s;
      await video.play().catch(() => undefined);
      return video;
    };

    (async () => {
      const result = await startCamera(attach);
      if (cancelled) {
        if (result.ok) stopStream(result.stream);
        return;
      }
      if (!result.ok) {
        dispatch({ type: "camera_failed", failure: result.failure, fps: result.fps });
        return;
      }
      stream = result.stream;
      dispatch({ type: "camera_ok", fps: result.fps });
      try {
        await link.connect(stream);
        if (!cancelled) dispatch({ type: "connected" });
      } catch {
        if (!cancelled) dispatch({ type: "connect_failed" });
      }
    })();

    return () => {
      cancelled = true;
      void link.close();
      stopStream(stream);
      linkRef.current = null;
    };
  }, [session, cameraAttempt, videoRef]);

  // The token's lifetime is the conversation's lifetime.
  useEffect(() => {
    const ms = new Date(session.expires_at).getTime() - Date.now();
    if (!Number.isFinite(ms)) return;
    const id = setTimeout(() => setExpired(true), Math.max(0, ms));
    return () => clearTimeout(id);
  }, [session.expires_at]);

  // Phrases are kept in memory for the whole conversation, so they survive the network going away.
  const [phrasesAttempt, setPhrasesAttempt] = useState(0);
  useEffect(() => {
    let live = true;
    api
      .phrases(context.id)
      .then((list) => live && setPhrases({ kind: "ready", phrases: list }))
      .catch(() => live && setPhrases({ kind: "failed" }));
    return () => {
      live = false;
    };
  }, [context.id, phrasesAttempt]);
  const loadPhrases = useCallback(() => {
    setPhrases({ kind: "loading" });
    setPhrasesAttempt((n) => n + 1);
  }, []);

  // Stop pressed mid-sign: give the worker a moment to close it, then go on with what was recognised.
  useEffect(() => {
    if (deaf.phase.kind !== "reading") return;
    const id = setTimeout(() => dispatch({ type: "read_timeout" }), TIMING.readTimeoutMs);
    return () => clearTimeout(id);
  }, [deaf.phase.kind]);

  // A recording left running stops on its own before the worker's segment limit.
  useEffect(() => {
    if (deaf.phase.kind !== "recording") return;
    const id = setTimeout(() => dispatch({ type: "record_stop" }), TIMING.maxRecordingMs);
    return () => clearTimeout(id);
  }, [deaf.phase.kind]);

  useEffect(() => {
    if (deaf.phase.kind !== "sent") return;
    const id = setTimeout(() => dispatch({ type: "sent_shown" }), TIMING.sentConfirmationMs);
    return () => clearTimeout(id);
  }, [deaf.phase]);

  // Release the microphone and stop any audio when the conversation screen goes away.
  useEffect(
    () => () => {
      recordingRef.current?.cancel();
      audioRef.current?.pause();
      if (handoffRef.current) clearTimeout(handoffRef.current);
    },
    [],
  );

  const speak = useCallback(
    async (text: string) => {
      audioRef.current?.pause();
      if (text.length > LIMITS.ttsMaxChars) return setVoice("unavailable");
      setVoice("loading");
      try {
        const blob = await api.tts(text, outputLang);
        const url = URL.createObjectURL(blob);
        const audio = new Audio(url);
        audioRef.current = audio;
        const done = () => {
          URL.revokeObjectURL(url);
          setVoice("idle");
        };
        audio.onended = done;
        audio.onerror = () => {
          URL.revokeObjectURL(url);
          setVoice("unavailable");
        };
        setVoice("playing");
        await audio.play();
      } catch {
        setVoice("unavailable");
      }
    },
    [outputLang],
  );

  // The deaf person sees the result first; then the screen hands over and the voice starts with it.
  const handOff = useCallback(
    (say: string | null, ms: number) => {
      if (handoffRef.current) clearTimeout(handoffRef.current);
      handoffRef.current = setTimeout(() => {
        handoffRef.current = null;
        setView("hearing");
        vibrate("messageArrived");
        if (say) void speak(say);
      }, ms);
    },
    [speak],
  );

  const send = useCallback(async () => {
    if (deaf.phase.kind !== "review") return;
    const confirmed = confirmedRecognition(deaf.phase.recognition, deaf.phase.picks);
    const glosses = confirmed.signs.map((s) => s.gloss);
    const signs: SentSign[] = confirmed.signs.map((s) => ({ glossId: s.gloss_id, gloss: s.gloss }));
    dispatch({ type: "send" });
    const targets: OutputLang[] = uiLang === outputLang ? [outputLang] : [outputLang, uiLang];
    try {
      const translation = await api.translate(confirmed, context.id, targets);
      const text = translation[outputLang] ?? glosses.join(" ");
      // A sign signed twice is still one doubtful word for the reader.
      const uncertain = [...new Set(confirmed.signs.filter((s) => translation.uncertain.includes(s.gloss_id)).map((s) => s.gloss))];
      // Text first, voice second: the hearing person reads before the audio starts.
      setMessage({ kind: "translation", text, uncertain });
      pushTurn({ from: "deaf", kind: "translation", text, uncertain, signs });
      dispatch({ type: "sent", text: translation[uiLang] ?? glosses.join(" "), signs });
      handOff(text, TIMING.handoffMs);
    } catch (error) {
      if (asApiError(error).code === "LLM_FAILED") {
        // Without a sentence, the hearing person still gets exactly what was signed and confirmed.
        setMessage({ kind: "glosses", glosses });
        pushTurn({ from: "deaf", kind: "glosses", text: glosses.join(" · "), uncertain: [], signs });
        setVoice("unavailable");
        dispatch({ type: "sent", text: glosses.join(" "), signs });
        handOff(null, TIMING.handoffMs);
      } else {
        dispatch({ type: "send_failed" });
      }
    }
  }, [deaf.phase, uiLang, outputLang, context.id, handOff, pushTurn]);

  const redo = useCallback(() => {
    void linkRef.current?.send({ v: 1, type: "control.reset", data: {} });
    dispatch({ type: "redo" });
  }, []);

  const recordStart = useCallback(() => {
    if (!CAN_RECORD.has(deaf.phase.kind)) return;
    const link = linkRef.current;
    // Start from a clean segment: anything the worker had half-read before Record is discarded.
    void link?.send({ v: 1, type: "control.reset", data: {} });
    if (handoffRef.current) clearTimeout(handoffRef.current);
    handoffRef.current = null;
    dispatch({ type: "record_start", at: Date.now() });
    setReply(null);
    vibrate("signingStarted");
    // Demo mode has no worker: Record plays the contract's example message as if it had been signed.
    if (MOCK_MODE) link?.simulateSigning?.();
  }, [deaf.phase.kind]);

  const recordStop = useCallback(() => {
    dispatch({ type: "record_stop" });
    vibrate("signingEnded");
  }, []);

  const showPhrase = useCallback(
    (phrase: Phrase) => {
      const text = phrase[outputLang];
      setMessage({ kind: "phrase", text });
      pushTurn({ from: "deaf", kind: "phrase", text, uncertain: [], signs: [] });
      dispatch({ type: "sent", text: phrase[uiLang], signs: [] });
      handOff(text, TIMING.phraseHandoffMs);
    },
    [outputLang, uiLang, handOff, pushTurn],
  );

  const glossReply = useCallback(
    async (text: string, lang: SpeechLang) => {
      setReply({ transcript: text, status: "glossing", gloss: null });
      pushTurn({ from: "staff", kind: "reply", text, uncertain: [], signs: [] });
      try {
        const gloss = await api.gloss(text.slice(0, LIMITS.glossMaxChars), lang, context.id);
        setReply({ transcript: text, status: "ready", gloss });
      } catch {
        setReply({ transcript: text, status: "failed", gloss: null });
      }
      // The reply is the deaf person's to watch: hand the screen back to them.
      setView("deaf");
      vibrate("messageArrived");
    },
    [context.id, pushTurn],
  );

  const stopMic = useCallback(async () => {
    const recording = recordingRef.current;
    if (!recording) return;
    recordingRef.current = null;
    vibrate("recordingStopped");
    setMic({ kind: "processing" });
    try {
      const audio = await recording.stop();
      const result = await api.asr(audio, speechLang);
      setMic({ kind: "idle" });
      await glossReply(result.text, result.lang);
    } catch (error) {
      setMic(error instanceof RecorderError ? { kind: "failed", failure: error.failure } : { kind: "api_failed", error: asApiError(error) });
    }
  }, [speechLang, glossReply]);

  const startMic = useCallback(async () => {
    if (recordingRef.current || startingRef.current) return;
    audioRef.current?.pause();
    startingRef.current = true;
    setMic({ kind: "starting" });
    try {
      recordingRef.current = await startRecording(() => void stopMic());
      vibrate("recordingStarted");
      setMic({ kind: "recording", startedAt: Date.now() });
    } catch (error) {
      setMic({ kind: "failed", failure: error instanceof RecorderError ? error.failure : "unknown" });
    } finally {
      startingRef.current = false;
    }
  }, [stopMic]);

  const sendTyped = useCallback(
    (text: string) => {
      setMic({ kind: "idle" });
      void glossReply(text, LANG_META[outputLang].speech);
    },
    [outputLang, glossReply],
  );

  return {
    deaf,
    dispatch,
    message,
    voice,
    mic,
    reply,
    phrases,
    expired,
    speechLang,
    setSpeechLang,
    view,
    setView,
    thread,
    actions: {
      recordStart,
      recordStop,
      send,
      redo,
      showPhrase,
      speak,
      startMic,
      stopMic,
      sendTyped,
      loadPhrases,
      dismissReply: () => setReply(null),
      resetMic: () => setMic({ kind: "idle" }),
      retryCamera: () => {
        dispatch({ type: "camera_retry" });
        setCameraAttempt((n) => n + 1);
      },
      close: () => {
        void linkRef.current?.close();
      },
    },
  };
}

export type ConversationModel = ReturnType<typeof useConversation>;

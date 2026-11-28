// Every tunable number in the front end lives here (root CLAUDE.md: no magic numbers).

const rawApiUrl = process.env.NEXT_PUBLIC_API_URL ?? "";

/** API origin only. Contract paths already start with /api/v1, so a trailing /api/v1 here would double it. */
export const API_ORIGIN = rawApiUrl.replace(/\/+$/, "");

/** Mock mode serves contracts/examples.json and simulates the worker, so the UI runs without the API or LiveKit. */
export const MOCK_MODE = process.env.NEXT_PUBLIC_MOCK === "1";

/** A real build without an API origin is a deployment mistake; the app says so instead of silently mocking. */
export const CONFIG_MISSING = !MOCK_MODE && API_ORIGIN === "";

export const APP_ENV = process.env.NEXT_PUBLIC_APP_ENV ?? "local";

export const CAMERA = {
  /** Team minimum for recognition. Measured after the stream starts, never requested as a hard `min`. */
  targetFps: 30,
  ideal: { width: 1280, height: 720 },
  fallback: { width: 640, height: 480 },
  trackName: "sign-cam",
  maxBitrate: 2_500_000,
} as const;

export const LIVEKIT = {
  topic: "ishara",
  protocolVersion: 1,
} as const;

export const AUDIO = {
  maxDurationMs: 30_000,
  maxBytes: 2 * 1024 * 1024,
  /** PCM fallback for browsers whose MediaRecorder cannot produce webm or ogg (the contract accepts webm, ogg, wav). */
  wavSampleRate: 16_000,
  /** A press shorter than this starts recording in tap mode: tap again to stop. */
  tapThresholdMs: 350,
} as const;

export const LIMITS = {
  ttsMaxChars: 500,
  glossMaxChars: 1_000,
} as const;

export const CLIPS = {
  speeds: [1, 0.75] as const,
  /** How long a word stays on screen when its clip fails to load. */
  missingClipHoldMs: 1_400,
} as const;

export const TIMING = {
  /** Requests that answer faster than this show no loading state, so the screen does not flicker. */
  loadingDelayMs: 300,
  sentConfirmationMs: 2_400,
} as const;

/** navigator.vibrate patterns: every state change also has a visual cue, vibration is the extra channel. */
export const VIBRATION = {
  signingStarted: [40],
  signingEnded: [40, 60, 40],
  messageArrived: [120],
  recordingStarted: [30],
  recordingStopped: [30, 50, 30],
  error: [200, 80, 200],
} as const;

export const MOCK_TIMING = {
  networkMs: 450,
  workerReadyMs: 900,
  signingMs: 2_600,
  readingMs: 700,
} as const;

import { DisconnectReason, LocalVideoTrack, Room, RoomEvent, Track } from "livekit-client";
import { MOCK_EXAMPLES } from "@/lib/api/mock";
import type { BrowserMessage, Session, WorkerMessage } from "@/lib/api/types";
import { CAMERA, LIVEKIT, MOCK_MODE, MOCK_TIMING } from "@/lib/settings";
import { encodeBrowserMessage, parseWorkerMessage } from "./messages";

export interface LinkEvents {
  onMessage(message: WorkerMessage): void;
  /** The room closed without the user ending the conversation. */
  onLost(): void;
}

/** The browser's only channel to the recognition worker: publish the camera, receive recognition JSON. */
export interface WorkerLink {
  connect(stream: MediaStream): Promise<void>;
  send(message: BrowserMessage): Promise<void>;
  close(): Promise<void>;
  /** Mock mode only: plays the contract's example segment as if the person had signed it. */
  simulateSigning?: () => void;
}

export function createWorkerLink(session: Session, events: LinkEvents): WorkerLink {
  return MOCK_MODE ? mockLink(events) : liveKitLink(session, events);
}

function liveKitLink(session: Session, events: LinkEvents): WorkerLink {
  const room = new Room({ adaptiveStream: false, dynacast: false, disconnectOnPageLeave: true });
  let closing = false;

  room.on(RoomEvent.DataReceived, (payload, _participant, _kind, topic) => {
    if (topic !== LIVEKIT.topic) return;
    const message = parseWorkerMessage(payload);
    if (message) events.onMessage(message);
  });
  room.on(RoomEvent.Disconnected, (reason) => {
    if (!closing && reason !== DisconnectReason.CLIENT_INITIATED) events.onLost();
  });

  return {
    async connect(stream) {
      await room.connect(session.livekit_url, session.token, { autoSubscribe: false });
      const [track] = stream.getVideoTracks();
      if (!track) throw new Error("no video track");
      // userProvidedTrack: the camera belongs to the page, so LiveKit must not stop it on unpublish.
      const local = new LocalVideoTrack(track, undefined, true);
      await room.localParticipant.publishTrack(local, {
        name: CAMERA.trackName,
        source: Track.Source.Camera,
        simulcast: false,
        videoEncoding: { maxBitrate: CAMERA.maxBitrate, maxFramerate: CAMERA.targetFps },
      });
    },
    async send(message) {
      await room.localParticipant.publishData(encodeBrowserMessage(message), { reliable: true, topic: LIVEKIT.topic });
    },
    async close() {
      closing = true;
      await room.disconnect();
    },
  };
}

function mockLink(events: LinkEvents): WorkerLink {
  const timers = new Set<ReturnType<typeof setTimeout>>();
  const later = (ms: number, message: WorkerMessage) => {
    const id = setTimeout(() => {
      timers.delete(id);
      events.onMessage(message);
    }, ms);
    timers.add(id);
  };
  const cancel = () => {
    timers.forEach(clearTimeout);
    timers.clear();
  };

  return {
    async connect() {
      later(MOCK_TIMING.workerReadyMs, MOCK_EXAMPLES["dc.worker.ready"].value);
    },
    async send(message) {
      if (message.type === "control.reset") cancel();
    },
    async close() {
      cancel();
    },
    simulateSigning() {
      cancel();
      const { signingMs, readingMs } = MOCK_TIMING;
      later(0, MOCK_EXAMPLES["dc.signing.started"].value);
      later(signingMs / 2, MOCK_EXAMPLES["dc.recognition.partial"].value);
      later(signingMs, MOCK_EXAMPLES["dc.signing.ended"].value);
      later(signingMs + readingMs, MOCK_EXAMPLES["dc.recognition.final"].value);
    },
  };
}

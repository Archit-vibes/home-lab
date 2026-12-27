// Tap to start, tap to stop, and send the recording as it is made (docs/contracts.md section 8).
import { newId, type ConnectionState, type JarvisSocket, type SocketEvent } from "../../api/socket";
import type { ClipSource } from "../../api/types";
import type { Recording } from "../../audio/recorder";
import { NOT_SENT, type Conversation } from "../command/conversation";

export const NO_MICROPHONE = "Can't use the microphone. Check that this page may use it.";
export const LOST = "The connection was lost. Nothing was sent.";
export const CANCELLED = "Recording cancelled. Nothing was sent.";
/** Used when the server's limit can't be read. */
export const DEFAULT_CLIP_SECONDS = 30;

export interface MicState {
  /** `starting` and `stopping` are the moments around the recording, when a tap does nothing. */
  phase: "idle" | "starting" | "listening" | "stopping";
  /** Recordings sent and not yet answered. */
  thinking: number;
  connection: ConnectionState;
  notice: string | null;
}

export interface MicDeps {
  socket: Pick<JarvisSocket, "state" | "subscribe" | "startClip" | "sendAudio" | "endClip" | "cancelClip">;
  conversation: Pick<Conversation, "shown" | "startClip" | "endClip" | "dropClip">;
  record: (onPart: (part: Blob) => void) => Promise<Recording>;
  source: () => ClipSource;
  clipSeconds: () => Promise<number>;
  /** Stops any spoken reply, so that it is not recorded. */
  quiet: (id: string) => void;
}

interface Clip {
  id: string;
  recording: Recording | null;
  timer?: ReturnType<typeof setTimeout>;
}

export function createMic(deps: MicDeps) {
  const { socket, conversation } = deps;
  let state: MicState = { phase: "idle", thinking: 0, connection: socket.state, notice: null };
  const listeners = new Set<() => void>();
  // The recording in hand. Anything that belongs to another one is thrown away.
  let clip: Clip | null = null;
  const waiting = new Set<string>();

  const update = (change: Partial<MicState>) => {
    state = { ...state, ...change, thinking: waiting.size };
    for (const listener of listeners) listener();
  };

  /** Lets go of the recording in hand: the microphone is turned off and no more of it is sent. */
  const release = (): Clip | null => {
    const given = clip;
    clip = null;
    clearTimeout(given?.timer);
    void given?.recording?.stop();
    return given;
  };

  const abandon = (reason: string) => {
    const given = release();
    if (given?.recording) conversation.dropClip(given.id, reason);
    update({ phase: "idle" });
  };

  const stop = async () => {
    const given = clip;
    if (!given?.recording || state.phase !== "listening") return;
    clearTimeout(given.timer);
    update({ phase: "stopping" });
    // The last parts are sent while this waits.
    await given.recording.stop();
    if (clip !== given) return;
    clip = null;
    if (socket.endClip(given.id)) {
      waiting.add(given.id);
      conversation.endClip(given.id);
    } else conversation.dropClip(given.id, LOST);
    update({ phase: "idle" });
  };

  const start = async () => {
    if (socket.state !== "open") {
      update({ notice: NOT_SENT });
      return;
    }
    const given: Clip = { id: newId(), recording: null };
    clip = given;
    deps.quiet(given.id);
    update({ phase: "starting", notice: null });
    const limit = deps.clipSeconds().catch(() => DEFAULT_CLIP_SECONDS);
    // Nothing may be sent before `clip.start`.
    let started = false;
    const early: Blob[] = [];
    let recording: Recording;
    try {
      recording = await deps.record((part) => {
        if (clip !== given) return;
        if (started) socket.sendAudio(part);
        else early.push(part);
      });
    } catch {
      if (clip === given) {
        clip = null;
        update({ phase: "idle", notice: NO_MICROPHONE });
      }
      return;
    }
    // Given up while the browser was asking for the microphone.
    if (clip !== given) {
      void recording.stop();
      return;
    }
    // What was on the screen when recording began is what a spoken yes may answer.
    if (!socket.startClip(given.id, recording.mime, deps.source(), conversation.shown())) {
      void recording.stop();
      clip = null;
      update({ phase: "idle", notice: NOT_SENT });
      return;
    }
    given.recording = recording;
    started = true;
    for (const part of early) socket.sendAudio(part);
    conversation.startClip(given.id);
    update({ phase: "listening" });
    const began = Date.now();
    void limit.then((seconds) => {
      if (clip !== given) return;
      given.timer = setTimeout(() => void stop(), seconds * 1000 - (Date.now() - began));
    });
  };

  const onEvent = (event: SocketEvent) => {
    if (event.type === "state") {
      if (event.state !== "open") {
        waiting.clear();
        abandon(LOST);
      }
      update({ connection: event.state, notice: event.state === "open" ? null : state.notice });
    } else if (event.type === "result" || event.type === "error") {
      // The server refused the clip while it was being recorded; the conversation shows why.
      if (event.type === "error" && event.id === clip?.id) {
        release();
        update({ phase: "idle" });
      } else if (waiting.delete(event.id)) update({});
    }
  };
  socket.subscribe(onEvent);

  return {
    get: () => state,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    /** The mic button. */
    tap: (): Promise<void> => {
      if (state.phase === "idle") return start();
      return stop();
    },
    /** The page leaves the button behind: nothing more is recorded or sent. */
    cancel: () => {
      if (!clip) return;
      if (clip.recording) socket.cancelClip(clip.id);
      abandon(CANCELLED);
    },
  };
}

export type Mic = ReturnType<typeof createMic>;

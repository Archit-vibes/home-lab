// Plays the spoken replies, one sentence after another (docs/contracts.md sections 8 and 14).
import type { SocketEvent } from "../api/socket";

/** What is used of an `<audio>` element. */
export interface AudioElement {
  src: string;
  play: () => Promise<void>;
  pause: () => void;
  onended: ((event: never) => unknown) | null;
  onerror: ((event: never) => unknown) | null;
}

export interface PlayerDeps {
  subscribe: (listener: (event: SocketEvent) => void) => () => void;
  createElement: () => AudioElement;
  createUrl: (data: ArrayBuffer, mime: string) => string;
  revokeUrl: (url: string) => void;
}

/** A short silence, played on a tap so that iOS Safari lets the same element play later. */
export const SILENCE =
  "data:audio/wav;base64,UklGRjQAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YRAAAAAAAAAAAAAAAAAAAAAAAAAA";

/** Ids are `c<number>`, rising with each input. */
const order = (id: string) => Number(id.slice(1));

export function createPlayer(deps: PlayerDeps) {
  let element: AudioElement | null = null;
  let unlocked = false;
  // Null when nothing is playing.
  let current: string | null = null;
  let queue: string[] = [];
  // Replies to inputs older than this one are no longer spoken.
  let from = 0;
  let speaking = false;
  // Audio that waits for a tap, rather than being skipped, when the browser blocks sound.
  const held = new Set<string>();
  let interrupts = 0;
  // The reply to "lock" has arrived: it is heard out on the locked screen.
  let farewell = false;
  const listeners = new Set<() => void>();

  const audio = () => (element ??= deps.createElement());

  const setSpeaking = (next: boolean) => {
    if (next === speaking) return;
    speaking = next;
    for (const listener of listeners) listener();
  };

  const playNext = () => {
    if (current !== null) return;
    const url = queue.shift();
    if (url === undefined) {
      setSpeaking(false);
      return;
    }
    current = url;
    const done = () => {
      // Not if it was stopped meanwhile.
      if (current !== url) return;
      deps.revokeUrl(url);
      current = null;
      playNext();
    };
    const player = audio();
    player.src = url;
    player.onended = done;
    player.onerror = done;
    setSpeaking(true);
    // A refused or broken sentence is skipped: the text is on the screen.
    player.play().catch((error: unknown) => {
      const blocked = (error as { name?: string } | null)?.name === "NotAllowedError";
      if (blocked && held.has(url) && current === url) {
        current = null;
        queue.unshift(url);
        setSpeaking(false);
      } else done();
    });
  };

  const stop = () => {
    held.clear();
    for (const url of queue) deps.revokeUrl(url);
    queue = [];
    if (current !== null) {
      deps.revokeUrl(current);
      current = null;
      audio().pause();
    }
    setSpeaking(false);
  };

  deps.subscribe((event) => {
    if (event.type === "audio" && order(event.id) >= from) {
      queue.push(deps.createUrl(event.data, event.mime));
      playNext();
    } else if (event.type === "result" && event.result.action === "lock.lock" && event.result.status === "ok") {
      farewell = true;
    } else if (event.type === "state" && event.state === "locked") {
      if (!farewell) stop();
      farewell = false;
    }
  });

  return {
    /** Call from a tap or a key press. */
    unlock: () => {
      if (current === null && queue.length > 0) {
        playNext(); // what was blocked
        return;
      }
      if (unlocked || current !== null) return;
      const player = audio();
      player.onended = null;
      player.onerror = null;
      player.src = SILENCE;
      player.play().then(
        () => {
          unlocked = true;
        },
        () => undefined, // the next tap tries again
      );
    },
    /** A new input was sent: stop talking about the older ones. */
    interrupt: (id: string) => {
      from = order(id);
      interrupts += 1;
      farewell = false;
      stop();
    },
    speaking: () => speaking,
    /** Take before asking for audio that `say` will be given. */
    mark: () => interrupts,
    /** Queue audio behind what is playing, unless an input was sent since `mark`. */
    say: (urls: readonly string[], mark: number) => {
      if (mark !== interrupts) return;
      for (const url of urls) {
        held.add(url);
        queue.push(url);
      }
      playNext();
    },
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
  };
}

export type Player = ReturnType<typeof createPlayer>;

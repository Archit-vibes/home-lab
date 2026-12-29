// Due notices (core/notices.py): a socket of its own, open on locked pages too (D-080). It sends nothing,
// so it can't touch a waiting question. Each notice is shown and said once.
import type { Lock } from "./api/lock";
import type { WebSocketLike } from "./api/socket";

export const RETRY_MS = 10_000;
/** The server pings every 25 s: longer than this without a word and the connection is dead. */
export const SILENT_MS = 60_000;
const SEEN_KEY = "jarvis.notices";

export interface NoticesDeps {
  create: () => WebSocketLike;
  lock: Lock;
  show: (text: string) => void;
  /** All the sentences of one notice, so that nothing else is said between them. */
  say: (parts: readonly ArrayBuffer[], mime: string) => void;
  /** While true (a recording), audio waits. */
  busy: () => boolean;
  storage?: Pick<Storage, "getItem" | "setItem">;
}

type Message = { type?: unknown; id?: unknown; text?: unknown; mime?: unknown };

export function createNotices(deps: NoticesDeps) {
  const seen = new Set<string>((deps.storage?.getItem(SEEN_KEY) ?? "").split(" ").filter(Boolean));
  // Shown on the locked page; the unlocked one has them in the conversation.
  let shown: readonly string[] = [];
  const listeners = new Set<() => void>();
  let waiting: ArrayBuffer[][] = [];
  let parts: ArrayBuffer[] = [];
  let socket: WebSocketLike | null = null;
  let timer: ReturnType<typeof setTimeout> | undefined;
  // The notice whose audio is wanted, and the type of the frame that is next.
  let wanted: string | null = null;
  let mime: string | null = null;

  const update = (next: readonly string[]) => {
    shown = next;
    for (const listener of listeners) listener();
  };

  const flush = () => {
    if (deps.busy()) return;
    const held = waiting;
    waiting = [];
    for (const sentences of held) deps.say(sentences, "audio/wav");
  };

  const receive = (data: unknown) => {
    if (data instanceof ArrayBuffer) {
      if (mime !== null) parts.push(data);
      mime = null;
      return;
    }
    mime = null;
    let message: Message;
    try {
      message = JSON.parse(String(data)) as Message;
    } catch {
      return;
    }
    const { type, id, text } = message;
    if (type === "notice" && typeof id === "string" && typeof text === "string") {
      wanted = seen.has(id) ? null : id;
      parts = [];
      if (!wanted) return;
      seen.add(id);
      deps.storage?.setItem(SEEN_KEY, [...seen].slice(-50).join(" "));
      update([...shown, text].slice(-5));
      deps.show(text);
    } else if (type === "audio" && id === wanted && typeof message.mime === "string") {
      mime = message.mime;
    } else if (type === "notice.end" && id === wanted && parts.length > 0) {
      waiting.push(parts);
      parts = [];
      flush();
    }
  };

  const drop = () => {
    clearTimeout(timer);
    mime = null;
    if (!socket) return;
    const old = socket;
    socket = null;
    old.onopen = old.onmessage = old.onclose = null;
    old.close();
  };

  const retry = () => {
    drop();
    timer = setTimeout(open, RETRY_MS);
  };

  const watch = () => {
    clearTimeout(timer);
    timer = setTimeout(retry, SILENT_MS);
  };

  const open = () => {
    drop();
    socket = deps.create();
    socket.binaryType = "arraybuffer";
    socket.onmessage = ({ data }) => {
      watch();
      receive(data);
    };
    // Also a browser that never unlocked: it is closed at once and asks again later.
    socket.onclose = retry;
    watch();
  };

  return {
    connect: () => {
      open();
      // The server reads the cookies at the handshake, and an unlock brings new ones.
      deps.lock.subscribe(() => {
        if (!deps.lock.get()) update([]);
        open();
      });
    },
    /** Call when `busy` may have changed. */
    flush,
    get: () => shown,
    subscribe: (listener: () => void) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
  };
}

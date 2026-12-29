// The WebSocket of docs/contracts.md section 8. Nothing is queued or sent again: a send either goes
// out on the open connection or returns false, so a command can't run twice.
import { authStatus } from "./client";
import { lock as sharedLock, type Lock } from "./lock";
import type { Answer, AudioHeader, ClientMessage, ClipSource, CommandResult, ServerMessage } from "./types";

export const PING_MS = 25_000;
export const CONNECT_TIMEOUT_MS = 10_000;
export const MAX_RETRY_MS = 10_000;
const LOCKED_CLOSE = 4401;
const ORIGIN_CLOSE = 4403;
// Too many connections, and a server that is not working: trying again at once helps neither.
const BUSY_CLOSE = 1013;
const BROKEN_CLOSE = 1011;
const OPEN = 1;

export type ConnectionState = "connecting" | "open" | "lost" | "busy" | "locked";

export type SocketEvent =
  | { type: "state"; state: ConnectionState }
  | { type: "result"; id: string; result: CommandResult }
  | (AudioHeader & { data: ArrayBuffer })
  | { type: "audio.end"; id: string; ok: boolean }
  | { type: "error"; id: string; code: string; message: string };

export interface WebSocketLike {
  binaryType: string;
  readonly readyState: number;
  send: (data: string | ArrayBuffer | Blob) => void;
  close: () => void;
  onopen: (() => void) | null;
  onmessage: ((event: { data: unknown }) => void) | null;
  onclose: ((event: { code: number }) => void) | null;
}

export interface SocketDeps {
  create: () => WebSocketLike;
  lock: Lock;
  /** Asked after a handshake fails: a close before accept reaches a browser without its code. */
  checkLocked: () => Promise<boolean>;
}

type Fields = Record<string, unknown>;

const isObject = (value: unknown): value is Fields => typeof value === "object" && value !== null;
const isString = (value: unknown): value is string => typeof value === "string";
const isNullableString = (value: unknown): boolean => value === null || isString(value);

/** The message in a text frame, or null if it is not one of section 8. */
export function parseMessage(text: string): ServerMessage | null {
  let value: unknown;
  try {
    value = JSON.parse(text);
  } catch {
    return null;
  }
  if (!isObject(value)) return null;
  const { type, id } = value;
  if (type === "locked" || type === "pong") return { type };
  if (!isString(id)) return null;
  const valid =
    (type === "result" &&
      isString(value.status) &&
      isString(value.reply) &&
      isString(value.personality) &&
      isNullableString(value.action) &&
      isNullableString(value.heard) &&
      isNullableString(value.suggestion) &&
      (value.link === undefined ||
        (isObject(value.link) &&
          isString(value.link.url) &&
          value.link.url.startsWith("https://") &&
          isString(value.link.label))) &&
      (value.confirm === null ||
        (isObject(value.confirm) && isString(value.confirm.id) && isString(value.confirm.expires_at)))) ||
    (type === "audio" && Number.isInteger(value.seq) && typeof value.filler === "boolean" && isString(value.mime)) ||
    (type === "audio.end" && typeof value.ok === "boolean") ||
    (type === "error" && isString(value.code) && isString(value.message));
  return valid ? (value as unknown as ServerMessage) : null;
}

let lastId = 0;
/** An id for a message, unique in this page load. */
export const newId = (): string => `c${String(++lastId)}`;

export class JarvisSocket {
  state: ConnectionState = "connecting";
  private readonly listeners = new Set<(event: SocketEvent) => void>();
  private socket: WebSocketLike | null = null;
  private header: AudioHeader | null = null;
  private started = false;
  private attempts = 0;
  private answered = true;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;
  private connectTimer: ReturnType<typeof setTimeout> | undefined;
  private pingTimer: ReturnType<typeof setInterval> | undefined;

  constructor(private readonly deps: SocketDeps) {
    deps.lock.subscribe(() => {
      if (!this.started) return;
      this.drop();
      if (deps.lock.get()) this.setState("locked");
      else {
        this.attempts = 0;
        this.setState("connecting");
        this.open();
      }
    });
  }

  subscribe(listener: (event: SocketEvent) => void): () => void {
    this.listeners.add(listener);
    return () => void this.listeners.delete(listener);
  }

  connect(): void {
    if (this.started) return;
    this.started = true;
    if (this.deps.lock.get()) this.setState("locked");
    else this.open();
  }

  stop(): void {
    this.started = false;
    this.drop();
  }

  /** `shown`: the id of the question on the screen, if any: a yes answers no other. */
  sendText(id: string, text: string, shown?: string): boolean {
    return this.send({ type: "text", id, text, confirm_id: shown });
  }

  sendConfirm(id: string, confirmId: string, answer: Answer): boolean {
    return this.send({ type: "confirm", id, confirm_id: confirmId, answer });
  }

  startClip(id: string, mime: string, source: ClipSource, shown?: string): boolean {
    return this.send({ type: "clip.start", id, mime, source, confirm_id: shown });
  }

  sendAudio(data: ArrayBuffer | Blob): boolean {
    if (this.socket?.readyState !== OPEN) return false;
    this.socket.send(data);
    return true;
  }

  endClip(id: string): boolean {
    return this.send({ type: "clip.end", id });
  }

  cancelClip(id: string): boolean {
    return this.send({ type: "clip.cancel", id });
  }

  private send(message: ClientMessage): boolean {
    if (this.socket?.readyState !== OPEN) return false;
    this.socket.send(JSON.stringify(message));
    return true;
  }

  private emit(event: SocketEvent): void {
    for (const listener of this.listeners) listener(event);
  }

  private setState(state: ConnectionState): void {
    if (state === this.state) return;
    this.state = state;
    this.emit({ type: "state", state });
  }

  /** Forgets the current connection and its timers; nothing more is heard from it. */
  private drop(): void {
    clearTimeout(this.retryTimer);
    clearTimeout(this.connectTimer);
    clearInterval(this.pingTimer);
    this.header = null;
    const socket = this.socket;
    if (!socket) return;
    this.socket = null;
    socket.onopen = socket.onmessage = socket.onclose = null;
    socket.close();
  }

  private retry(delay = Math.min(1000 * 2 ** this.attempts, MAX_RETRY_MS), state: "lost" | "busy" = "lost"): void {
    this.drop();
    this.setState(state);
    this.attempts += 1;
    this.retryTimer = setTimeout(() => {
      this.open();
    }, delay);
  }

  private open(): void {
    let socket: WebSocketLike;
    try {
      socket = this.deps.create();
    } catch {
      this.retry();
      return;
    }
    this.socket = socket;
    socket.binaryType = "arraybuffer";
    let opened = false;
    this.connectTimer = setTimeout(() => {
      this.retry();
    }, CONNECT_TIMEOUT_MS);
    socket.onopen = () => {
      opened = true;
      clearTimeout(this.connectTimer);
      this.attempts = 0;
      this.answered = true;
      this.pingTimer = setInterval(() => {
        this.ping();
      }, PING_MS);
      this.setState("open");
    };
    socket.onmessage = ({ data }) => {
      this.receive(data);
    };
    socket.onclose = ({ code }) => {
      if (code === LOCKED_CLOSE) {
        this.deps.lock.set(true);
        return;
      }
      // A server that refuses accepts and then closes, so `open` has already reset the backoff.
      if (code === BUSY_CLOSE) this.retry(MAX_RETRY_MS, "busy");
      else this.retry(code === ORIGIN_CLOSE || code === BROKEN_CLOSE ? MAX_RETRY_MS : undefined);
      if (!opened) void this.askIfLocked();
    };
  }

  private async askIfLocked(): Promise<void> {
    try {
      if (await this.deps.checkLocked()) this.deps.lock.set(true);
    } catch {
      // The server is unreachable; the retry goes on.
    }
  }

  private ping(): void {
    // Nothing since the last ping: the connection is dead even though it has not closed.
    if (!this.answered) {
      this.retry();
      return;
    }
    this.answered = false;
    this.send({ type: "ping" });
  }

  private receive(data: unknown): void {
    this.answered = true;
    const header = this.header;
    this.header = null;
    if (data instanceof ArrayBuffer) {
      if (header) this.emit({ ...header, data });
      return;
    }
    const message = typeof data === "string" ? parseMessage(data) : null;
    if (!message) return;
    switch (message.type) {
      case "locked":
        this.deps.lock.set(true);
        break;
      case "audio":
        this.header = message;
        break;
      case "result": {
        const { type, id, ...result } = message;
        this.emit({ type, id, result });
        break;
      }
      case "audio.end":
      case "error":
        this.emit(message);
        break;
      case "pong":
        break;
    }
  }
}

export const socket = new JarvisSocket({
  create: () => {
    const scheme = location.protocol === "https:" ? "wss" : "ws";
    return new WebSocket(`${scheme}://${location.host}/api/ws`) as unknown as WebSocketLike;
  },
  lock: sharedLock,
  checkLocked: async () => !(await authStatus()).unlocked,
});

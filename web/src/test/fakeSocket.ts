// A WebSocket that does what the test says.
import { createLock } from "../api/lock";
import { JarvisSocket, type SocketEvent, type WebSocketLike } from "../api/socket";

export class FakeSocket implements WebSocketLike {
  binaryType = "blob";
  readyState = 0;
  closed = false;
  sent: (string | ArrayBuffer | Blob)[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: { data: unknown }) => void) | null = null;
  onclose: ((event: { code: number }) => void) | null = null;

  send(data: string | ArrayBuffer | Blob): void {
    this.sent.push(data);
  }
  close(): void {
    this.closed = true;
    this.readyState = 3;
  }
  open(): void {
    this.readyState = 1;
    this.onopen?.();
  }
  receive(message: unknown): void {
    const raw = typeof message === "string" || message instanceof ArrayBuffer;
    this.onmessage?.({ data: raw ? message : JSON.stringify(message) });
  }
  /** Lets fake time pass with the server answering pings, so that the connection stays up. */
  passTime(ms: number, advance: (ms: number) => void): void {
    for (let left = ms; left > 0; left -= 20_000) {
      this.receive({ type: "pong" });
      advance(Math.min(left, 20_000));
    }
  }
  drop(code = 1006): void {
    this.readyState = 3;
    this.onclose?.({ code });
  }
  json(): unknown[] {
    return this.sent.map((data) => JSON.parse(data as string) as unknown);
  }
}

export function fakeConnection(isLocked: () => Promise<boolean> = () => Promise.resolve(false)) {
  const sockets: FakeSocket[] = [];
  const lock = createLock();
  const socket = new JarvisSocket({
    create: () => {
      const made = new FakeSocket();
      sockets.push(made);
      return made;
    },
    lock,
    checkLocked: isLocked,
  });
  const events: SocketEvent[] = [];
  socket.subscribe((event) => events.push(event));
  const last = (): FakeSocket => {
    const found = sockets.at(-1);
    if (!found) throw new Error("no connection was made");
    return found;
  };
  return { socket, sockets, lock, events, last };
}

export const result = (id: string, fields: object = {}) => ({
  type: "result",
  id,
  status: "ok",
  reply: "Noted.",
  personality: "jarvis",
  action: "notes.add",
  heard: null,
  suggestion: null,
  confirm: null,
  ...fields,
});

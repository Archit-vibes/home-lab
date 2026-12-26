import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, result } from "../test/fakeSocket";
import { CONNECT_TIMEOUT_MS, MAX_RETRY_MS, PING_MS, parseMessage } from "./socket";

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

function opened() {
  const fake = fakeConnection();
  fake.socket.connect();
  fake.last().open();
  fake.events.length = 0;
  return fake;
}

describe("JarvisSocket sending", () => {
  it("sends the section 8 messages", () => {
    const { socket, last } = opened();
    socket.sendText("c1", "note x");
    socket.sendConfirm("c2", "k", "no");
    socket.startClip("c3", "audio/mp4", "phone");
    socket.endClip("c3");
    socket.cancelClip("c3");
    expect(last().json()).toEqual([
      { type: "text", id: "c1", text: "note x" },
      { type: "confirm", id: "c2", confirm_id: "k", answer: "no" },
      { type: "clip.start", id: "c3", mime: "audio/mp4", source: "phone" },
      { type: "clip.end", id: "c3" },
      { type: "clip.cancel", id: "c3" },
    ]);
  });

  it("sends audio bytes as they are", () => {
    const { socket, last } = opened();
    const bytes = new ArrayBuffer(4);
    expect(socket.sendAudio(bytes)).toBe(true);
    expect(last().sent).toEqual([bytes]);
    expect(last().binaryType).toBe("arraybuffer");
  });

  it("refuses to send without a connection and never sends later", () => {
    const { socket, sockets, last } = fakeConnection();
    socket.connect();
    expect(socket.sendText("c1", "note x")).toBe(false);
    expect(socket.sendAudio(new ArrayBuffer(1))).toBe(false);
    last().drop();
    vi.advanceTimersByTime(1000);
    last().open();
    expect(sockets.flatMap((made) => made.sent)).toEqual([]);
  });
});

describe("JarvisSocket receiving", () => {
  it("passes on results, errors and audio.end", () => {
    const { events, last } = opened();
    last().receive(result("c1"));
    last().receive({ type: "error", id: "c2", code: "too_large", message: "Too long." });
    last().receive({ type: "audio.end", id: "c1", ok: false });
    last().receive({ type: "pong" });
    expect(events).toEqual([
      {
        type: "result",
        id: "c1",
        result: {
          status: "ok",
          reply: "Noted.",
          personality: "jarvis",
          action: "notes.add",
          heard: null,
          suggestion: null,
          confirm: null,
        },
      },
      { type: "error", id: "c2", code: "too_large", message: "Too long." },
      { type: "audio.end", id: "c1", ok: false },
    ]);
  });

  it("pairs each audio header with the binary frame after it", () => {
    const { events, last } = opened();
    const header = { type: "audio", id: "c1", seq: 0, filler: true, mime: "audio/wav" };
    const bytes = new ArrayBuffer(8);
    last().receive(header);
    last().receive(bytes);
    expect(events).toEqual([{ ...header, data: bytes }]);
  });

  it("drops a binary frame without a header just before it", () => {
    const { events, last } = opened();
    last().receive(new ArrayBuffer(1));
    last().receive({ type: "audio", id: "c1", seq: 0, filler: false, mime: "audio/wav" });
    last().receive({ type: "pong" });
    last().receive(new ArrayBuffer(1));
    expect(events).toEqual([]);
  });

  it("ignores bad frames and stays open", () => {
    const { socket, events, last } = opened();
    for (const frame of ["not json", "null", "[]", '"x"', '{"type":"nope","id":"a"}']) last().receive(frame);
    last().receive(result("c1", { reply: 5 }));
    last().receive(result("c1", { confirm: { id: 1 } }));
    last().receive({ type: "audio", id: "c1", seq: "0", filler: false, mime: "audio/wav" });
    last().receive({ type: "audio.end", id: "c1" });
    last().receive({ type: "error", code: "bad_request", message: "no id" });
    expect(events).toEqual([]);
    expect(socket.state).toBe("open");
  });

  it("parses a confirmation", () => {
    const confirm = { id: "k", expires_at: "2026-01-01T00:00:00Z" };
    expect(parseMessage(JSON.stringify(result("c1", { confirm })))).toMatchObject({ confirm });
  });
});

describe("JarvisSocket connection", () => {
  it("pings every 25 s while the server answers", () => {
    const { last } = opened();
    vi.advanceTimersByTime(PING_MS);
    last().receive({ type: "pong" });
    vi.advanceTimersByTime(PING_MS);
    expect(last().json()).toEqual([{ type: "ping" }, { type: "ping" }]);
  });

  it("gives up a silent connection", () => {
    const { socket, sockets, last } = opened();
    vi.advanceTimersByTime(PING_MS * 2);
    expect(socket.state).toBe("lost");
    expect(sockets[0]?.closed).toBe(true);
    vi.advanceTimersByTime(1000);
    expect(sockets).toHaveLength(2);
    last().open();
    expect(socket.state).toBe("open");
  });

  it("reconnects with a growing, limited delay that starts again after success", () => {
    const { socket, sockets, last } = opened();
    for (const delay of [1000, 2000, 4000, 8000, MAX_RETRY_MS, MAX_RETRY_MS]) {
      const count = sockets.length;
      last().drop();
      expect(socket.state).toBe("lost");
      vi.advanceTimersByTime(delay - 1);
      expect(sockets).toHaveLength(count);
      vi.advanceTimersByTime(1);
      expect(sockets).toHaveLength(count + 1);
    }
    last().open();
    last().drop();
    const count = sockets.length;
    vi.advanceTimersByTime(1000);
    expect(sockets).toHaveLength(count + 1);
  });

  it("abandons a handshake that never ends", () => {
    const { socket, sockets } = fakeConnection();
    socket.connect();
    vi.advanceTimersByTime(CONNECT_TIMEOUT_MS);
    expect(socket.state).toBe("lost");
    expect(sockets[0]?.closed).toBe(true);
  });

  it.each([
    ["a locked message", (fake: ReturnType<typeof opened>) => { fake.last().receive({ type: "locked" }); }],
    ["close 4401", (fake: ReturnType<typeof opened>) => { fake.last().drop(4401); }],
    ["a locked answer over HTTP", (fake: ReturnType<typeof opened>) => { fake.lock.set(true); }],
  ])("stops on %s and reconnects only after unlocking", (_name, lockIt) => {
    const fake = opened();
    lockIt(fake);
    expect(fake.lock.get()).toBe(true);
    expect(fake.socket.state).toBe("locked");
    fake.last().receive(result("c1"));
    vi.advanceTimersByTime(60_000);
    expect(fake.sockets).toHaveLength(1);
    expect(fake.events).toEqual([{ type: "state", state: "locked" }]);
    fake.lock.set(false);
    expect(fake.sockets).toHaveLength(2);
    fake.last().open();
    expect(fake.socket.state).toBe("open");
  });

  it("asks whether it is locked after a refused handshake", async () => {
    const { socket, lock, last } = fakeConnection(() => Promise.resolve(true));
    socket.connect();
    last().drop();
    await vi.advanceTimersByTimeAsync(0);
    expect(lock.get()).toBe(true);
    expect(socket.state).toBe("locked");
  });

  it("keeps retrying when that question fails too", async () => {
    const { socket, sockets, lock, last } = fakeConnection(() => Promise.reject(new Error("offline")));
    socket.connect();
    last().drop();
    await vi.advanceTimersByTimeAsync(1000);
    expect(lock.get()).toBe(false);
    expect(sockets).toHaveLength(2);
  });

  it("stops for good when told to", () => {
    const { socket, sockets, last } = opened();
    socket.stop();
    vi.advanceTimersByTime(60_000);
    expect(last().closed).toBe(true);
    expect(sockets).toHaveLength(1);
  });
});

// The server accepts a refused handshake and then closes it, so `open` comes first (contracts section 8).
describe("JarvisSocket refused handshake", () => {
  it("waits the longest delay every time after close 4403", () => {
    const { socket, sockets, lock, last } = fakeConnection();
    socket.connect();
    for (let count = 1; count <= 3; count++) {
      last().open();
      last().drop(4403);
      expect(socket.state).toBe("lost");
      vi.advanceTimersByTime(MAX_RETRY_MS - 1);
      expect(sockets).toHaveLength(count);
      vi.advanceTimersByTime(1);
      expect(sockets).toHaveLength(count + 1);
    }
    expect(lock.get()).toBe(false);
  });

  it("shows locked after close 4401 and does not reconnect", () => {
    const { socket, sockets, lock, last } = fakeConnection();
    socket.connect();
    last().open();
    last().drop(4401);
    vi.advanceTimersByTime(60_000);
    expect(lock.get()).toBe(true);
    expect(socket.state).toBe("locked");
    expect(sockets).toHaveLength(1);
  });
});

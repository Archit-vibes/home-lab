import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, FakeSocket, result } from "../test/fakeSocket";
import { createLock } from "./lock";
import { JarvisSocket, PING_MS, parseMessage } from "./socket";

beforeEach(() => {
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

const header = { type: "audio", id: "c1", seq: 0, filler: false, mime: "audio/wav" };

describe("JarvisSocket failures", () => {
  it("retries when the socket can't even be made", () => {
    let fail = true;
    const create = vi.fn(() => {
      if (fail) throw new Error("no");
      return new FakeSocket();
    });
    const socket = new JarvisSocket({ create, lock: createLock(), checkLocked: () => Promise.resolve(false) });
    socket.connect();
    expect(socket.state).toBe("lost");
    fail = false;
    vi.advanceTimersByTime(1000);
    expect(create).toHaveBeenCalledTimes(2);
  });

  it("does not connect while locked, and does once unlocked", () => {
    const fake = fakeConnection();
    fake.lock.set(true);
    fake.socket.connect();
    fake.socket.connect();
    expect([fake.socket.state, fake.sockets.length]).toEqual(["locked", 0]);
    fake.lock.set(false);
    expect(fake.sockets).toHaveLength(1);
  });

  it("does not send while the connection is closing", () => {
    const fake = fakeConnection();
    fake.socket.connect();
    fake.last().open();
    fake.last().readyState = 2;
    expect(fake.socket.sendText("c1", "x")).toBe(false);
    expect(fake.socket.sendConfirm("c2", "k", "yes")).toBe(false);
    expect(fake.last().sent).toEqual([]);
  });

  it("does not carry an audio header over to a new connection", () => {
    const fake = fakeConnection();
    fake.socket.connect();
    fake.last().open();
    fake.last().receive(header);
    fake.last().drop();
    vi.advanceTimersByTime(1000);
    fake.last().open();
    fake.events.length = 0;
    fake.last().receive(new ArrayBuffer(4));
    expect(fake.events).toEqual([]);
  });

  it("stops pinging a dropped connection", () => {
    const fake = fakeConnection();
    fake.socket.connect();
    fake.last().open();
    const first = fake.last();
    first.drop();
    vi.advanceTimersByTime(PING_MS * 2);
    expect(first.sent).toEqual([]);
  });

  it.each([
    "",
    "{",
    '{"type":"result"}',
    JSON.stringify(result("c1", { confirm: undefined })),
    JSON.stringify(result("c1", { confirm: {} })),
    JSON.stringify(result("c1", { heard: 5 })),
    JSON.stringify({ ...header, seq: 1.5 }),
    JSON.stringify({ type: "audio.end", id: "c1", ok: "true" }),
    JSON.stringify({ type: "error", id: "c1", code: "bad_request" }),
    JSON.stringify({ type: "pong-ish", id: "c1" }),
  ])("refuses the frame %s", (frame) => {
    expect(parseMessage(frame)).toBeNull();
  });
});

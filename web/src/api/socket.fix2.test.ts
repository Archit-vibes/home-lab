import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection } from "../test/fakeSocket";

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
  return fake;
}

describe("a busy server (BS-34)", () => {
  it.each([1013, 1011])("waits 10 s after close %i, and says it is busy", (code) => {
    const { socket, sockets, last } = opened();
    // Every time, although each connection opens before it is closed.
    for (const made of [2, 3]) {
      last().drop(code);
      expect(socket.state).toBe("busy");
      vi.advanceTimersByTime(9_999);
      expect(sockets).toHaveLength(made - 1);
      vi.advanceTimersByTime(1);
      expect(sockets).toHaveLength(made);
      expect(socket.state).toBe("busy");
      last().open();
      expect(socket.state).toBe("open");
    }
  });

  it("says the connection is lost when the next try fails for another reason", () => {
    const { socket, last } = opened();
    last().drop(1013);
    vi.advanceTimersByTime(10_000);
    last().drop();
    expect(socket.state).toBe("lost");
  });

  it("still reconnects after 1 s when an open connection just drops", () => {
    const { sockets, last } = opened();
    last().drop();
    vi.advanceTimersByTime(1_000);
    expect(sockets).toHaveLength(2);
  });
});

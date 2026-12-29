import { describe, expect, it, vi } from "vitest";
import { createLock } from "./api/lock";
import { createNotices } from "./notices";
import { FakeSocket } from "./test/fakeSocket";

describe("notices", () => {
  it("shows and says each once, also after a reconnect, and waits out a recording", () => {
    const sockets: FakeSocket[] = [];
    const lock = createLock();
    let recording = true;
    const show = vi.fn();
    const say = vi.fn();
    const notices = createNotices({
      create: () => {
        const made = new FakeSocket();
        sockets.push(made);
        return made;
      },
      lock,
      show,
      say,
      busy: () => recording,
    });
    notices.connect();
    const deliver = () => {
      const socket = sockets.at(-1);
      socket?.receive({ type: "notice", id: "r:1", text: "Reminder: tea" });
      socket?.receive({ type: "audio", id: "r:1", mime: "audio/wav" });
      socket?.receive(new ArrayBuffer(4));
      socket?.receive({ type: "notice.end", id: "r:1" });
    };
    deliver();
    expect(show).toHaveBeenCalledExactlyOnceWith("Reminder: tea");
    expect(say).not.toHaveBeenCalled();
    recording = false;
    notices.flush();
    expect(say).toHaveBeenCalledTimes(1);
    lock.set(true); // a new connection, on which the server may send it again
    expect(sockets).toHaveLength(2);
    deliver();
    expect(show).toHaveBeenCalledTimes(1);
    expect(say).toHaveBeenCalledTimes(1);
    expect(notices.get()).toEqual(["Reminder: tea"]);
  });
});

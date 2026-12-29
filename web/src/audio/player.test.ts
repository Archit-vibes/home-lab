import { describe, expect, it, vi } from "vitest";
import type { SocketEvent } from "../api/socket";
import { createPlayer, SILENCE, type AudioElement } from "./player";

class Element implements AudioElement {
  src = "";
  played: string[] = [];
  paused = 0;
  onended: (() => void) | null = null;
  onerror: (() => void) | null = null;
  refuse = false;
  play(): Promise<void> {
    this.played.push(this.src);
    return this.refuse ? Promise.reject(new Error("NotAllowedError")) : Promise.resolve();
  }
  pause(): void {
    this.paused += 1;
  }
}

function setup() {
  const element = new Element();
  let emit: (event: SocketEvent) => void = () => undefined;
  const revoked: string[] = [];
  let made = 0;
  const createElement = vi.fn(() => element);
  const player = createPlayer({
    subscribe: (listener) => {
      emit = listener;
      return () => undefined;
    },
    createElement,
    createUrl: () => `url${String((made += 1))}`,
    revokeUrl: (url) => revoked.push(url),
  });
  const heard = (id: string, seq = 0) => {
    emit({ type: "audio", id, seq, filler: false, mime: "audio/wav", data: new ArrayBuffer(4) });
  };
  const changes: boolean[] = [];
  player.subscribe(() => changes.push(player.speaking()));
  return { element, player, heard, emit: (event: SocketEvent) => { emit(event); }, revoked, changes, createElement };
}

const flush = () => new Promise((resolve) => setTimeout(resolve, 0));

describe("player", () => {
  it("plays sentences in order and says when it is speaking", () => {
    const { element, heard, revoked, changes } = setup();
    heard("c1", 0);
    heard("c1", 1);
    expect(element.played).toEqual(["url1"]);
    element.onended?.();
    expect(element.played).toEqual(["url1", "url2"]);
    element.onended?.();
    expect(revoked).toEqual(["url1", "url2"]);
    expect(changes).toEqual([true, false]);
  });

  it("stops when a new input is sent, and does not speak older replies afterwards", () => {
    const { element, player, heard, revoked } = setup();
    heard("c1", 0);
    heard("c1", 1);
    const ended = element.onended;
    player.interrupt("c2");
    expect(element.paused).toBe(1);
    expect(player.speaking()).toBe(false);
    expect(revoked.sort()).toEqual(["url1", "url2"]);
    ended?.(); // a late event of what was stopped
    heard("c1", 2);
    expect(element.played).toEqual(["url1"]);
    heard("c2");
    expect(element.played).toHaveLength(2);
  });

  it("goes on past a sentence that cannot be played", async () => {
    const { element, player, heard } = setup();
    element.refuse = true;
    heard("c1", 0);
    heard("c1", 1);
    await flush();
    expect(element.played).toEqual(["url1", "url2"]);
    expect(player.speaking()).toBe(false);
    element.refuse = false;
    heard("c3");
    element.onerror?.();
    expect(player.speaking()).toBe(false);
  });

  it("stops when the page locks", () => {
    const { element, player, heard, emit } = setup();
    heard("c1");
    emit({ type: "state", state: "lost" });
    expect(player.speaking()).toBe(true);
    emit({ type: "state", state: "locked" });
    expect(player.speaking()).toBe(false);
    expect(element.paused).toBe(1);
  });

  // iOS Safari: the element must first play from a gesture, and is then free to play on its own.
  it("unlocks once by playing silence on a tap, and tries again if refused", async () => {
    const { element, player, heard, createElement } = setup();
    element.refuse = true;
    player.unlock();
    await flush();
    element.refuse = false;
    player.unlock();
    await flush();
    player.unlock();
    expect(element.played).toEqual([SILENCE, SILENCE]);
    heard("c1");
    expect(createElement).toHaveBeenCalledOnce();
    expect(element.played.at(-1)).toBe("url1");
  });

  it("does not interrupt a reply to unlock", () => {
    const { element, player, heard } = setup();
    heard("c1");
    player.unlock();
    expect(element.played).toEqual(["url1"]);
  });
});

describe("player with a lock and a briefing", () => {
  it("lets the reply to lock finish on the locked screen", () => {
    const { element, heard, emit } = setup();
    const result = { status: "ok", action: "lock.lock" } as Extract<SocketEvent, { type: "result" }>["result"];
    emit({ type: "result", id: "c1", result });
    heard("c1");
    emit({ type: "state", state: "locked" });
    expect(element.paused).toBe(0);
    emit({ type: "state", state: "locked" });
    expect(element.paused).toBe(1);
  });

  it("keeps blocked briefing audio for the next tap, and drops it after a newer input", async () => {
    const { element, player } = setup();
    element.play = () => {
      element.played.push(element.src);
      return Promise.reject(Object.assign(new Error("blocked"), { name: "NotAllowedError" }));
    };
    player.say(["brief"], player.mark());
    await flush();
    player.unlock();
    expect(element.played).toEqual(["brief", "brief"]);
    const before = player.mark();
    player.interrupt("c1");
    player.say(["late"], before);
    expect(element.played).not.toContain("late");
  });
});

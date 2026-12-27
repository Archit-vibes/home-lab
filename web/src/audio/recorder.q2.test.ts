// `record` against a stand-in that behaves as MediaRecorder does: it stops later, not at once,
// and hands over its last data before `onstop`.
import { afterEach, describe, expect, it, vi } from "vitest";
import { MAX_PART_BYTES, record } from "./recorder";

interface Options {
  supported?: string[];
  deny?: boolean;
  failAt?: "construct" | "start";
}

function browser({ supported = ["audio/mp4"], deny = false, failAt }: Options = {}) {
  const stopTrack = vi.fn();
  const getUserMedia = vi.fn(() =>
    deny
      ? Promise.reject(new Error("NotAllowedError"))
      : Promise.resolve({ getTracks: () => [{ stop: stopTrack }, { stop: stopTrack }] }),
  );
  const made: FakeRecorder[] = [];

  class FakeRecorder {
    static isTypeSupported = (type: string) => supported.includes(type);
    state = "inactive";
    slice = 0;
    stops = 0;
    ondataavailable: ((event: { data: Blob }) => void) | null = null;
    onstop: (() => void) | null = null;
    constructor() {
      if (failAt === "construct") throw new Error("NotSupportedError");
      made.push(this);
    }
    start(slice: number) {
      if (failAt === "start") throw new Error("InvalidStateError");
      this.state = "recording";
      this.slice = slice;
    }
    stop() {
      this.stops += 1;
      this.end("tail");
    }
    /** Also what the browser does by itself when the microphone goes away. */
    end(tail: string) {
      this.state = "inactive";
      queueMicrotask(() => {
        this.ondataavailable?.({ data: new Blob([tail]) });
        this.onstop?.();
      });
    }
  }

  vi.stubGlobal("MediaRecorder", FakeRecorder);
  vi.stubGlobal("navigator", { mediaDevices: { getUserMedia }, userAgent: "" });
  const last = () => {
    const found = made.at(-1);
    if (!found) throw new Error("no recorder was made");
    return found;
  };
  return { getUserMedia, stopTrack, last };
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("record", () => {
  it("hands over the last part and turns the microphone off before stop resolves", async () => {
    const { last, stopTrack } = browser();
    const parts: Blob[] = [];
    const recording = await record((part) => parts.push(part));
    expect(recording.mime).toBe("audio/mp4");
    expect(last().slice).toBeGreaterThan(0);
    expect(stopTrack).not.toHaveBeenCalled();
    await recording.stop();
    expect(await new Blob(parts).text()).toBe("tail");
    expect(stopTrack).toHaveBeenCalledTimes(2);
  });

  it("can be stopped twice", async () => {
    const { last } = browser();
    const recording = await record(() => undefined);
    await Promise.all([recording.stop(), recording.stop()]);
    expect(last().stops).toBe(1);
  });

  it("releases the microphone when the browser ends the recording itself, and stop still resolves", async () => {
    const { last, stopTrack } = browser();
    const recording = await record(() => undefined);
    last().end("cut");
    await recording.stop();
    expect(stopTrack).toHaveBeenCalledTimes(2);
    expect(last().stops).toBe(0);
  });

  it("splits a part too large for one message and skips an empty one", async () => {
    const { last } = browser();
    const sizes: number[] = [];
    await record((part) => sizes.push(part.size));
    last().ondataavailable?.({ data: new Blob([]) });
    last().ondataavailable?.({ data: new Blob([new Uint8Array(MAX_PART_BYTES + 1)]) });
    expect(sizes).toEqual([MAX_PART_BYTES, 1]);
  });

  it("does not ask for the microphone when no format can be recorded", async () => {
    const { getUserMedia } = browser({ supported: ["audio/ogg"] });
    await expect(record(() => undefined)).rejects.toThrow("cannot record");
    expect(getUserMedia).not.toHaveBeenCalled();
  });

  it("rejects when the microphone is refused", async () => {
    browser({ deny: true });
    await expect(record(() => undefined)).rejects.toThrow("NotAllowedError");
  });

  it.each(["construct", "start"] as const)("turns the microphone off when the recorder fails to %s", async (failAt) => {
    const { stopTrack } = browser({ failAt });
    await expect(record(() => undefined)).rejects.toThrow();
    expect(stopTrack).toHaveBeenCalledTimes(2);
  });
});

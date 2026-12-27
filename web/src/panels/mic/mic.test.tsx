import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import type { Recording } from "../../audio/recorder";
import { fakeConnection, result } from "../../test/fakeSocket";
import { createConversation, NOT_SENT } from "../command/conversation";
import { CANCELLED, createMic, LOST, NO_MICROPHONE } from "./mic";
import { MicView, status } from "./MicView";

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse("2026-01-01T00:00:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

interface Options {
  mime?: string;
  seconds?: () => Promise<number>;
  refuse?: boolean;
}

/** A recorder the test drives: `part` gives data, `stop` hands over a last part first. */
function setup({ mime = "audio/mp4", seconds = () => Promise.resolve(30), refuse = false }: Options = {}) {
  const fake = fakeConnection();
  const conversation = createConversation(fake.socket);
  let part: (blob: Blob) => void = () => undefined;
  const stopped = vi.fn();
  let permit: () => void = () => undefined;
  const record = vi.fn((onPart: (blob: Blob) => void) => {
    part = onPart;
    const recording: Recording = {
      mime,
      stop: () => {
        stopped();
        return Promise.resolve().then(() => {
          onPart(new Blob(["last"]));
        });
      },
    };
    return new Promise<Recording>((resolve, reject) => {
      permit = () => {
        if (refuse) reject(new Error("NotAllowedError"));
        else resolve(recording);
      };
    });
  });
  const quiet = vi.fn();
  const mic = createMic({
    socket: fake.socket,
    conversation,
    record,
    source: () => "phone",
    clipSeconds: seconds,
    quiet,
  });
  fake.socket.connect();
  fake.last().open();
  const flush = () => vi.advanceTimersByTimeAsync(0);
  /** Tap, then let the microphone be granted. */
  const talk = async () => {
    void mic.tap();
    permit();
    await flush();
  };
  const sent = () =>
    fake.last().sent.map((data) => (typeof data === "string" ? (JSON.parse(data) as { type: string }).type : "audio"));
  const id = () => conversation.get().entries.at(-1)?.id ?? "";
  return { ...fake, mic, conversation, quiet, record, stopped, talk, flush, sent, id, part: (text: string) => { part(new Blob([text])); }, permit: () => { permit(); } };
}

describe("mic", () => {
  it("names the question that was on the screen when recording began (D-069)", async () => {
    const { mic, conversation, talk, flush, last } = setup();
    conversation.setDraft("launch rocket");
    conversation.submit();
    const typed = conversation.get().entries[0]?.id ?? "";
    const confirm = { id: "k1", expires_at: "2026-01-01T00:01:00Z" };
    last().receive(result(typed, { status: "confirm", confirm }));
    await talk();
    expect(last().json().at(-1)).toMatchObject({ type: "clip.start", confirm_id: "k1" });
    expect(conversation.get().confirm).toBeNull();
    void mic.tap();
    await flush();
  });

  it("is the newest input from clip.end, not from clip.start (D-068)", async () => {
    const { mic, conversation, talk, flush, last } = setup();
    await talk();
    conversation.setDraft("launch rocket");
    conversation.submit();
    const typed = conversation.get().entries.at(-1)?.id ?? "";
    const confirm = { id: "k1", expires_at: "2026-01-01T00:01:00Z" };
    last().receive(result(typed, { status: "confirm", confirm }));
    expect(conversation.get().confirm).toEqual(confirm);
    void mic.tap();
    await flush();
    expect(conversation.get().confirm).toBeNull();
  });

  it.each(["audio/webm;codecs=opus", "audio/mp4"])("sends a %s recording between clip.start and clip.end", async (mime) => {
    const { mic, talk, part, flush, sent, last, conversation } = setup({ mime });
    await talk();
    expect(mic.get().phase).toBe("listening");
    expect(last().json().at(-1)).toMatchObject({ type: "clip.start", mime, source: "phone" });
    part("one");
    void mic.tap();
    await flush();
    expect(sent()).toEqual(["clip.start", "audio", "audio", "clip.end"]);
    expect(mic.get()).toMatchObject({ phase: "idle", thinking: 1 });
    expect(conversation.get().entries).toHaveLength(1);
  });

  it("thinks until the answer arrives", async () => {
    const { mic, talk, flush, id, last } = setup();
    await talk();
    void mic.tap();
    await flush();
    const clip = id();
    last().receive(result("other"));
    expect(mic.get().thinking).toBe(1);
    last().receive(result(clip));
    expect(mic.get().thinking).toBe(0);
  });

  // AC-04: the limit is the server's, not one built into the page.
  it("stops by itself after the server's clip_seconds", async () => {
    const { mic, talk, sent } = setup({ seconds: () => Promise.resolve(5) });
    await talk();
    await vi.advanceTimersByTimeAsync(4_900);
    expect(mic.get().phase).toBe("listening");
    await vi.advanceTimersByTimeAsync(200);
    expect(mic.get().phase).toBe("idle");
    expect(sent().at(-1)).toBe("clip.end");
  });

  it("stops after 30 seconds when the limit can't be read", async () => {
    const { mic, talk } = setup({ seconds: () => Promise.reject(new Error("offline")) });
    await talk();
    await vi.advanceTimersByTimeAsync(29_900);
    expect(mic.get().phase).toBe("listening");
    await vi.advanceTimersByTimeAsync(200);
    expect(mic.get().phase).toBe("idle");
  });

  it("says when the microphone can't be used, and sends nothing", async () => {
    const { mic, talk, sent } = setup({ refuse: true });
    await talk();
    expect(mic.get()).toMatchObject({ phase: "idle", notice: NO_MICROPHONE });
    expect(sent()).toEqual([]);
  });

  it("does not record without a connection", async () => {
    const { mic, record, last } = setup();
    last().drop();
    await mic.tap();
    expect(mic.get().notice).toBe(NOT_SENT);
    expect(record).not.toHaveBeenCalled();
  });

  it("turns the microphone off and sends nothing more when the connection is lost", async () => {
    const { mic, talk, part, stopped, conversation, last, sockets } = setup();
    await talk();
    last().drop();
    part("late");
    await vi.advanceTimersByTimeAsync(60_000);
    expect(stopped).toHaveBeenCalled();
    expect(mic.get()).toMatchObject({ phase: "idle", thinking: 0 });
    expect(conversation.get().entries.at(-1)?.reply).toBe(LOST);
    expect(sockets.flatMap((made) => made.sent).filter((data) => data instanceof Blob)).toEqual([]);
  });

  it("stops recording when the server refuses the clip", async () => {
    const { mic, talk, stopped, id, last, sent, part } = setup();
    await talk();
    last().receive({ type: "error", id: id(), code: "too_large", message: "That clip is too large." });
    part("more");
    expect(stopped).toHaveBeenCalled();
    expect(mic.get().phase).toBe("idle");
    expect(sent()).toEqual(["clip.start"]);
  });

  it("cancels on leaving: the server is told and nothing runs", async () => {
    const { mic, talk, sent, stopped, conversation } = setup();
    await talk();
    mic.cancel();
    await vi.advanceTimersByTimeAsync(1_000);
    expect(sent()).toEqual(["clip.start", "clip.cancel"]);
    expect(stopped).toHaveBeenCalledOnce();
    expect(conversation.get().entries.at(-1)?.reply).toBe(CANCELLED);
  });

  it("turns off a microphone that is granted after leaving", async () => {
    const { mic, permit, flush, sent, stopped } = setup();
    void mic.tap();
    mic.cancel();
    permit();
    await flush();
    expect(sent()).toEqual([]);
    expect(stopped).toHaveBeenCalledOnce();
  });

  it("stops the spoken reply at the tap, before the microphone is on", () => {
    const { mic, quiet } = setup();
    void mic.tap();
    expect(quiet).toHaveBeenCalledOnce();
  });

  it("ignores taps while the microphone is being asked for", async () => {
    const { mic, record, talk } = setup();
    void mic.tap();
    void mic.tap();
    expect(record).toHaveBeenCalledOnce();
    expect(mic.get().phase).toBe("starting");
    await talk();
  });
});

describe("MicView", () => {
  const state = { phase: "idle", thinking: 0, connection: "open", notice: null } as const;
  const render = (change: object, speaking = false) =>
    renderToStaticMarkup(<MicView state={{ ...state, ...change }} speaking={speaking} onTap={() => undefined} />);

  it("shows listening, thinking and speaking", () => {
    expect(status({ ...state, phase: "listening" }, true)).toBe("Listening...");
    expect(status({ ...state, thinking: 1 }, true)).toBe("Thinking...");
    expect(status(state, true)).toBe("Speaking...");
    expect(status(state, false)).toBe("");
    expect(status({ ...state, notice: "No mic." }, false)).toBe("No mic.");
  });

  it("is a talk button that becomes stop, and is off without a connection", () => {
    expect(render({})).toContain(">Talk</button>");
    expect(render({ phase: "listening" })).toContain(">Stop and send</button>");
    expect(render({ connection: "lost" })).toContain('disabled=""');
    expect(render({ connection: "lost", phase: "listening" })).not.toContain('disabled=""');
  });
});

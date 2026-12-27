// The moments around the stop: the last part is still on its way.
import { describe, expect, it } from "vitest";
import { fakeConnection } from "../../test/fakeSocket";
import { createConversation } from "../command/conversation";
import { createMic } from "./mic";

async function listening() {
  const fake = fakeConnection();
  let finish: () => void = () => undefined;
  const stopped = new Promise<void>((resolve) => {
    finish = resolve;
  });
  const mic = createMic({
    socket: fake.socket,
    conversation: createConversation(fake.socket),
    record: () => Promise.resolve({ mime: "audio/mp4", stop: () => stopped }),
    source: () => "phone",
    clipSeconds: () => Promise.resolve(30),
    quiet: () => undefined,
  });
  fake.socket.connect();
  fake.last().open();
  await mic.tap();
  const types = () => (fake.last().json() as { type: string }[]).map((message) => message.type);
  const id = () => (fake.last().json().at(-1) as { id: string }).id;
  return { ...fake, mic, finish, types, id };
}

describe("mic while stopping", () => {
  it("sends clip.cancel and never clip.end when the panel is left", async () => {
    const { mic, finish, types } = await listening();
    const done = mic.tap();
    mic.cancel();
    finish();
    await done;
    expect(types()).toEqual(["clip.start", "clip.cancel"]);
    expect(mic.get()).toMatchObject({ phase: "idle", thinking: 0 });
  });

  it("sends no clip.end for a clip the server has just refused", async () => {
    const { mic, finish, types, id, last } = await listening();
    const clip = id();
    const done = mic.tap();
    last().receive({ type: "error", id: clip, code: "bad_request", message: "That recording took too long." });
    finish();
    await done;
    expect(types()).toEqual(["clip.start"]);
    expect(mic.get()).toMatchObject({ phase: "idle", thinking: 0 });
  });

  it("ignores a second tap until the recording has ended", async () => {
    const { mic, finish, types } = await listening();
    const done = mic.tap();
    await mic.tap();
    expect(mic.get().phase).toBe("stopping");
    finish();
    await done;
    expect(types()).toEqual(["clip.start", "clip.end"]);
    expect(mic.get()).toMatchObject({ phase: "idle", thinking: 1 });
  });
});

// What recordings do to the conversation and to a pending question (docs/contracts.md sections 8 and 14).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, result } from "../../test/fakeSocket";
import { createConversation, SPOKEN } from "./conversation";

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse("2026-01-01T00:00:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

const confirm = { id: "k1", expires_at: "2026-01-01T00:01:00Z" };
const question = { status: "confirm", reply: "Are you sure?", confirm };
const rejected = { status: "rejected", reply: "Sorry, I only listen to Archit." };

function setup() {
  const fake = fakeConnection();
  const inputs: string[] = [];
  const conversation = createConversation(fake.socket, (id) => inputs.push(id));
  fake.socket.connect();
  fake.last().open();
  const type = (text: string) => {
    conversation.setDraft(text);
    conversation.submit();
    return (fake.last().json().at(-1) as { id: string }).id;
  };
  const reply = (id: string, fields: object = {}) => {
    fake.last().receive(result(id, fields));
  };
  const fail = (id: string) => {
    fake.last().receive({ type: "error", id, code: "bad_request", message: "That clip could not be read." });
  };
  const shown = () => conversation.get().confirm;
  const ask = () => {
    reply(type("launch rocket"), question);
  };
  return { conversation, type, reply, fail, shown, ask, inputs, last: fake.last };
}

describe("a recording", () => {
  it("has its place from clip.start, and shows the words once they are known", () => {
    const { conversation, reply, inputs } = setup();
    conversation.startClip("v1");
    expect(conversation.get().entries).toMatchObject([{ id: "v1", command: SPOKEN, reply: null }]);
    expect(inputs).toEqual(["v1"]);
    reply("v1", { heard: "Jarvis, note milk", reply: "Noted." });
    expect(conversation.get().entries).toMatchObject([{ command: "Jarvis, note milk", reply: "Noted." }]);
  });

  it("hides the question while it is answered", () => {
    const { conversation, ask, shown } = setup();
    ask();
    conversation.startClip("v1");
    expect(shown()).toBeNull();
  });

  it.each([
    ["rejected", rejected],
    ["asked to repeat", { status: "rejected", reply: "Please say it again." }],
  ])("keeps the question when it is %s", (_, fields) => {
    const { conversation, ask, reply, shown } = setup();
    ask();
    conversation.startClip("v1");
    reply("v1", fields);
    expect(shown()).toEqual(confirm);
  });

  it("keeps the question when the server refuses it, or when it is given up", () => {
    const { conversation, ask, fail, shown } = setup();
    ask();
    conversation.startClip("v1");
    fail("v1");
    expect(shown()).toEqual(confirm);
    conversation.startClip("v2");
    conversation.dropClip("v2", "Recording cancelled.");
    expect(shown()).toEqual(confirm);
    expect(conversation.get().entries.find((entry) => entry.id === "v2")?.reply).toBe("Recording cancelled.");
  });

  it("keeps the question when two of them run nothing, in either order", () => {
    for (const order of [
      ["v1", "v2"],
      ["v2", "v1"],
    ]) {
      const { conversation, ask, reply, shown } = setup();
      ask();
      conversation.startClip("v1");
      conversation.startClip("v2");
      reply(order[0] ?? "", rejected);
      expect(shown()).toBeNull();
      reply(order[1] ?? "", rejected);
      expect(shown()).toEqual(confirm);
    }
  });

  it("does not bring the question back when something typed after it cancelled it", () => {
    const { conversation, ask, type, reply, shown } = setup();
    ask();
    conversation.startClip("v1");
    const later = type("note abc");
    reply("v1", rejected);
    expect(shown()).toBeNull();
    reply(later);
    expect(shown()).toBeNull();
  });

  it("drops the question once the words ran", () => {
    const { conversation, ask, reply, shown } = setup();
    ask();
    conversation.startClip("v1");
    reply("v1", { status: "ok", reply: "Launched." });
    expect(shown()).toBeNull();
  });

  it("shows the question again after a yes too short to check", () => {
    const { conversation, ask, reply, shown } = setup();
    ask();
    conversation.startClip("v1");
    reply("v1", { status: "confirm", reply: "Tap Yes or No.", confirm });
    expect(shown()).toEqual(confirm);
  });

  it("does not bring the question back when the connection is lost while it is recorded", () => {
    const { conversation, ask, shown, last } = setup();
    ask();
    conversation.startClip("v1");
    last().drop();
    conversation.dropClip("v1", "The connection was lost.");
    expect(shown()).toBeNull();
  });

  // Wave 1 bug-logic note: the clip's place is its place in send order.
  it("does not let its late answer clear a newer question", () => {
    const { conversation, type, reply, shown } = setup();
    conversation.startClip("v1");
    reply(type("launch rocket"), question);
    reply("v1", { status: "ok", reply: "Noted." });
    expect(shown()).toEqual(confirm);
  });

  it("shows a question that arrives for an older input once the recording has run nothing", () => {
    const { conversation, type, reply, shown } = setup();
    const slow = type("add dentist");
    conversation.startClip("v1");
    reply(slow, question);
    expect(shown()).toBeNull();
    reply("v1", rejected);
    expect(shown()).toEqual(confirm);
  });

  it("shows it at once when the recording ran nothing first", () => {
    const { conversation, type, reply, shown } = setup();
    const slow = type("add dentist");
    conversation.startClip("v1");
    reply("v1", rejected);
    reply(slow, question);
    expect(shown()).toEqual(confirm);
  });
});

// Which question a yes answers (D-068, D-069) and what a lost connection shows (TF-11).
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, result } from "../../test/fakeSocket";
import { ASK_AGAIN, createConversation } from "./conversation";

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse("2026-01-01T00:00:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

const confirm = { id: "k1", expires_at: "2026-01-01T00:01:00Z" };
const newer = { id: "k2", expires_at: "2026-01-01T00:01:00Z" };
const asks = (question: typeof confirm) => ({ status: "confirm", reply: "Are you sure?", confirm: question });
const rejected = { status: "rejected", reply: "Please say it again.", confirm: null };
const cancelled = { status: "cancelled", reply: "Cancelled. Nothing was done.", confirm: null };

function setup() {
  const fake = fakeConnection();
  const conversation = createConversation(fake.socket);
  fake.socket.connect();
  fake.last().open();
  const type = (text: string) => {
    conversation.setDraft(text);
    conversation.submit();
    return (fake.last().json().at(-1) as { id: string }).id;
  };
  const sent = () => fake.last().json().at(-1) as { confirm_id?: string };
  const reply = (id: string, fields: object = {}) => {
    fake.last().receive(result(id, fields));
  };
  const shown = () => conversation.get().confirm;
  return { ...fake, conversation, type, sent, reply, shown };
}

describe("a typed yes names the question on the screen", () => {
  it("sends its id", () => {
    const { type, reply, sent } = setup();
    reply(type("launch rocket"), asks(confirm));
    type("yes");
    expect(sent().confirm_id).toBe("k1");
  });

  it("sends none while the question has not arrived", () => {
    const { type, sent } = setup();
    type("launch rocket");
    type("yes");
    expect(sent()).not.toHaveProperty("confirm_id");
  });

  it("sends none once the buttons are gone", () => {
    const { type, reply, sent, last } = setup();
    reply(type("launch rocket"), asks(confirm));
    last().passTime(61_000, (ms) => vi.advanceTimersByTime(ms));
    type("yes");
    expect(sent()).not.toHaveProperty("confirm_id");
  });
});

describe("a recording is given when it ends", () => {
  it("is newer than what was typed while it was being made", () => {
    const { conversation, type, reply, shown } = setup();
    conversation.startClip("v1");
    const typed = type("launch rocket");
    reply(typed, asks(confirm));
    expect(shown()).toEqual(confirm);
    conversation.endClip("v1");
    expect(shown()).toBeNull();
    reply("v1", asks(newer));
    expect(shown()).toEqual(newer);
  });

  it("is not undone by a late reply to what was typed before it ended", () => {
    const { conversation, type, reply, shown } = setup();
    conversation.startClip("v1");
    const typed = type("launch rocket");
    conversation.endClip("v1");
    reply("v1", asks(newer));
    reply(typed, asks(confirm));
    expect(shown()).toEqual(newer);
  });

  it.each(["typed reply first", "clip reply first"])("gives the question back if it ran nothing: %s", (order) => {
    const { conversation, type, reply, shown } = setup();
    conversation.startClip("v1");
    const typed = type("launch rocket");
    conversation.endClip("v1");
    const replies = [() => { reply(typed, asks(confirm)); }, () => { reply("v1", rejected); }];
    if (order === "clip reply first") replies.reverse();
    for (const send of replies) send();
    expect(shown()).toEqual(confirm);
  });

  it("leaves a newer typed question when its own was cancelled", () => {
    const { conversation, type, reply, shown } = setup();
    conversation.startClip("v1");
    conversation.endClip("v1");
    reply(type("launch rocket"), asks(newer));
    reply("v1", cancelled);
    expect(shown()).toEqual(newer);
  });
});

describe("after a lost question (TF-11)", () => {
  function lose() {
    const page = setup();
    page.reply(page.type("launch rocket"), asks(confirm));
    const reconnect = () => {
      vi.advanceTimersByTime(10_000);
      page.last().open();
    };
    page.last().drop();
    reconnect();
    expect(page.conversation.get().notice).toBe(ASK_AGAIN);
    return { ...page, reconnect };
  }

  it.each([
    [1006, "lost"],
    [1013, "busy"],
  ])("gives way to what a later close %i says, and comes back", (code, state) => {
    const { conversation, last, reconnect } = lose();
    last().drop(code);
    expect(conversation.get()).toMatchObject({ connection: state, notice: null });
    reconnect();
    expect(conversation.get().notice).toBe(ASK_AGAIN);
  });

  it.each(["typed", "spoken"])("is not said again after a %s input", (how) => {
    const { conversation, type, last, reconnect } = lose();
    if (how === "typed") type("what time is it");
    else conversation.startClip("v1");
    last().drop();
    reconnect();
    expect(conversation.get().notice).toBeNull();
  });
});

describe("Yes and No sit under the question they answer (BL-49)", () => {
  it("moves the entry that asked to the end of the list", () => {
    const { conversation, type, reply, sent } = setup();
    conversation.startClip("clip");
    const typed = type("add dentist");
    conversation.endClip("clip");
    reply(typed, asks(confirm));
    reply("clip", { ...asks(newer), heard: "add lunch" });
    expect(sent()).toBeDefined();
    expect(conversation.get().entries.at(-1)?.id).toBe("clip");
  });
});

describe("a lost reply to a yes (TF-13)", () => {
  it("does not say to ask again", () => {
    const { conversation, type, reply, last } = setup();
    reply(type("launch rocket"), asks(confirm));
    conversation.answer("yes");
    last().drop();
    vi.advanceTimersByTime(30_000);
    last().open();
    expect(conversation.get().notice).not.toBe(ASK_AGAIN);
  });
});

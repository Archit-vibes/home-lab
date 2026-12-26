import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, result } from "../../test/fakeSocket";
import { createConversation } from "./conversation";

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse("2026-01-01T00:00:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

const confirm = { id: "k1", expires_at: "2026-01-01T00:01:00Z" };
const question = { status: "confirm", reply: "Are you sure?", confirm };

/** A conversation with a question open. */
function asked(asks = confirm) {
  const fake = fakeConnection();
  const conversation = createConversation(fake.socket);
  fake.socket.connect();
  fake.last().open();
  const lastId = () => (fake.last().json().at(-1) as { id: string }).id;
  const type = (text: string) => {
    conversation.setDraft(text);
    conversation.submit();
    return lastId();
  };
  const reply = (id: string, fields: object = {}) => {
    fake.last().receive(result(id, fields));
  };
  reply(type("launch rocket"), { ...question, confirm: asks });
  return { ...fake, conversation, type, reply, lastId, shown: () => conversation.get().confirm };
}

describe("the question when the connection is lost (TF-04)", () => {
  it("comes back when a typed input got no reply, and still expires", () => {
    const { type, last, shown } = asked();
    type("note abc");
    expect(shown()).toBeNull();
    last().drop();
    expect(shown()).toEqual(confirm);
    vi.advanceTimersByTime(60_000);
    expect(shown()).toBeNull();
  });

  it.each(["yes", "no"] as const)("comes back when %s got no reply", (answer) => {
    const { conversation, last, shown } = asked();
    conversation.answer(answer);
    last().drop();
    expect(shown()).toEqual(confirm);
  });

  it("comes back when several inputs got no reply", () => {
    const { type, last, shown } = asked();
    type("one");
    type("two");
    last().drop(1013);
    expect(shown()).toEqual(confirm);
  });

  it("stays away when it has expired", () => {
    const { type, last, shown } = asked();
    type("note abc");
    vi.advanceTimersByTime(60_000);
    last().drop();
    expect(shown()).toBeNull();
  });

  it("comes back when the phone's clock was already past the expiry", () => {
    const late = { id: "k1", expires_at: "2025-12-31T23:00:00Z" };
    const { type, last, shown } = asked(late);
    type("note abc");
    last().drop();
    expect(shown()).toEqual(late);
  });

  it("stays away after a normal reply", () => {
    const { type, reply, last, shown } = asked();
    reply(type("note abc"));
    last().drop();
    expect(shown()).toBeNull();
  });

  it("stays away after an error reply", () => {
    const { type, last, shown } = asked();
    const id = type("too long");
    last().receive({ type: "error", id, code: "too_large", message: "That is too long." });
    last().drop();
    expect(shown()).toBeNull();
  });

  it("stays away when the first of two inputs was answered", () => {
    const { type, reply, last, shown } = asked();
    const first = type("one");
    type("two");
    reply(first);
    last().drop();
    expect(shown()).toBeNull();
  });

  it("comes back when only an older input or an unrelated message was answered", () => {
    const { type, reply, lastId, conversation, last, shown } = asked();
    conversation.answer("no");
    reply(lastId());
    const slow = type("slow");
    reply(type("launch rocket"), question);
    type("note abc");
    reply(slow);
    last().receive({ type: "error", id: "v9", code: "bad_request", message: "No clip is open." });
    reply("v10", { status: "rejected", reply: "Sorry, I only listen to Archit." });
    last().drop();
    expect(shown()).toEqual(confirm);
  });

  it("does not come back once the page is locked", () => {
    const { type, last, shown } = asked();
    type("note abc");
    last().receive({ type: "locked" });
    expect(shown()).toBeNull();
  });
});

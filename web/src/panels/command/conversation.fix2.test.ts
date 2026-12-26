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

// D-064: the server cancels a question with its connection, so the page never offers it again (TF-08).
describe("the question when the connection is lost", () => {
  const notice = (fake: ReturnType<typeof asked>) => fake.conversation.get().notice;
  const back = (fake: ReturnType<typeof asked>) => {
    vi.advanceTimersByTime(20_000);
    fake.last().open();
  };

  it("goes at once, and the page says to ask again when it is back", () => {
    const fake = asked();
    fake.last().drop();
    expect(fake.shown()).toBeNull();
    back(fake);
    expect(fake.shown()).toBeNull();
    expect(notice(fake)).toBe(ASK_AGAIN);
    fake.type("note abc");
    expect(notice(fake)).toBeNull();
  });

  it.each(["note abc", "land the capsule"])("does not come back when %s got no reply", (text) => {
    const fake = asked();
    fake.type(text);
    fake.last().drop();
    expect(fake.shown()).toBeNull();
    back(fake);
    expect(fake.shown()).toBeNull();
    expect(notice(fake)).toBe(ASK_AGAIN);
  });

  it.each(["yes", "no"] as const)("does not come back when %s got no reply", (answer) => {
    const fake = asked();
    fake.conversation.answer(answer);
    fake.last().drop(1013);
    back(fake);
    expect(fake.shown()).toBeNull();
  });

  it("says nothing about a question when there was none", () => {
    const fake = asked();
    fake.reply(fake.type("note abc"));
    fake.last().drop();
    back(fake);
    expect(notice(fake)).toBeNull();
  });

  it("says nothing once the page is locked", () => {
    const fake = asked();
    fake.last().receive({ type: "locked" });
    expect(fake.shown()).toBeNull();
    expect(notice(fake)).toBeNull();
  });
});

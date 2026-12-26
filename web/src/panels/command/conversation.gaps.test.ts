import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, result } from "../../test/fakeSocket";
import { createConversation, NO_REPLY } from "./conversation";

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse("2026-01-01T00:00:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

const confirm = { id: "k1", expires_at: "2026-01-01T00:01:00Z" };
const question = { status: "confirm", reply: "Are you sure?", confirm };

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
  return { ...fake, conversation, type };
}

describe("conversation edges", () => {
  // The server keeps the newer command's question (contracts section 6), so the buttons must stay.
  it("keeps a question when an older, slower command replies after it", () => {
    const { conversation, type, last } = setup();
    const slow = type("read my notes");
    const asking = type("launch rocket");
    last().receive(result(asking, question));
    last().receive(result(slow, { reply: "You have no notes." }));
    expect(conversation.get().confirm).toEqual(confirm);
  });

  it("shows replies beside their own commands when they arrive out of order", () => {
    const { conversation, type, last } = setup();
    const first = type("one");
    const second = type("two");
    last().receive(result(second, { reply: "Second." }));
    last().receive(result(first, { reply: "First." }));
    expect(conversation.get().entries).toMatchObject([
      { command: "one", reply: "First." },
      { command: "two", reply: "Second." },
    ]);
  });

  it("marks every waiting command when the server locks", () => {
    const { conversation, type, last } = setup();
    type("one");
    type("two");
    last().receive({ type: "locked" });
    expect(conversation.get().entries.map((entry) => entry.reply)).toEqual([NO_REPLY, NO_REPLY]);
    expect(conversation.get().connection).toBe("locked");
  });

  it("keeps the question when an unrelated message is refused", () => {
    const { conversation, type, last } = setup();
    last().receive(result(type("launch rocket"), question));
    last().receive({ type: "error", id: "v9", code: "bad_request", message: "No clip is open." });
    expect(conversation.get().confirm).toEqual(confirm);
  });

  it("ignores Yes when nothing is asked", () => {
    const { conversation, last } = setup();
    conversation.answer("yes");
    expect(last().sent).toEqual([]);
    expect(conversation.get().entries).toEqual([]);
  });

  it("keeps a question whose expiry can't be read, for the server to judge", () => {
    const { conversation, type, last } = setup();
    last().receive(result(type("launch rocket"), { ...question, confirm: { id: "k1", expires_at: "soon" } }));
    last().passTime(600_000, vi.advanceTimersByTime.bind(vi));
    expect(conversation.get().confirm).toMatchObject({ id: "k1" });
  });

  it("does not let an old question's timer drop a new one", () => {
    const { conversation, type, last } = setup();
    last().receive(result(type("launch rocket"), question));
    vi.advanceTimersByTime(30_000);
    const newer = { id: "k2", expires_at: "2026-01-01T00:02:00Z" };
    last().receive(result(type("launch rocket"), { ...question, confirm: newer }));
    vi.advanceTimersByTime(31_000);
    expect(conversation.get().confirm).toEqual(newer);
  });
});

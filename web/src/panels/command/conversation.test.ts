import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { fakeConnection, result } from "../../test/fakeSocket";
import { BLOCKED, createConversation, NO_REPLY, NOT_SENT } from "./conversation";

beforeEach(() => {
  vi.useFakeTimers({ now: Date.parse("2026-01-01T00:00:00Z") });
});
afterEach(() => {
  vi.useRealTimers();
});

function setup() {
  const fake = fakeConnection();
  const conversation = createConversation(fake.socket);
  fake.socket.connect();
  fake.last().open();
  const type = (text: string) => {
    conversation.setDraft(text);
    conversation.submit();
  };
  const sent = () => fake.last().json() as { id: string; type: string; text?: string; answer?: string }[];
  const lastId = () => sent().at(-1)?.id ?? "";
  const ask = (expires_at = "2026-01-01T00:01:00Z") => {
    type("add dentist");
    const confirm = { id: "k1", expires_at };
    fake.last().receive(result(lastId(), { status: "confirm", reply: "Are you sure?", confirm }));
  };
  return { ...fake, conversation, type, sent, lastId, ask };
}

describe("conversation", () => {
  it("sends the text and shows its reply", () => {
    const { conversation, type, sent, lastId, last } = setup();
    type("note abc");
    expect(sent()).toMatchObject([{ type: "text", text: "note abc" }]);
    expect(conversation.get().draft).toBe("");
    expect(conversation.get().entries).toMatchObject([{ command: "note abc", reply: null }]);
    last().receive(result(lastId()));
    expect(conversation.get().entries).toMatchObject([{ command: "note abc", reply: "Noted." }]);
  });

  it("opens the page a reply brings once, and keeps its button", () => {
    const fake = fakeConnection();
    const openPage = vi.fn(() => true);
    const conversation = createConversation(fake.socket, undefined, openPage);
    fake.socket.connect();
    fake.last().open();
    const link = { url: "https://open.spotify.com/search/Yellow", label: "Open in Spotify" };
    fake.last().receive(result("c1", { reply: "Here's Yellow on Spotify.", link }));
    fake.last().receive(result("c2"));
    expect(openPage.mock.calls).toEqual([[link.url]]);
    expect(conversation.get().entries).toMatchObject([{ link }, { reply: "Noted." }]);
    fake.last().receive(result("c3", { link: { url: "javascript:alert(1)", label: "x" } }));
    expect(openPage).toHaveBeenCalledTimes(1);
    expect(conversation.get().notice).toBeNull();
    openPage.mockReturnValue(false);
    fake.last().receive(result("c4", { link }));
    expect(conversation.get().notice).toBe(BLOCKED);
  });

  it("sends nothing for blank text", () => {
    const { type, sent } = setup();
    type("   ");
    expect(sent()).toEqual([]);
  });

  it("keeps text typed while disconnected, and sends it only when asked again", () => {
    const { conversation, type, last, sockets } = setup();
    last().drop();
    type("note abc");
    expect(conversation.get()).toMatchObject({ draft: "note abc", notice: NOT_SENT, entries: [] });
    vi.advanceTimersByTime(1000);
    last().open();
    expect(conversation.get()).toMatchObject({ draft: "note abc", notice: null });
    expect(sockets.flatMap((made) => made.sent)).toEqual([]);
    conversation.submit();
    expect(last().json()).toMatchObject([{ text: "note abc" }]);
  });

  it("says when a sent command got no reply, and does not send it again", () => {
    const { conversation, type, last } = setup();
    type("note abc");
    last().drop();
    expect(conversation.get().entries).toMatchObject([{ command: "note abc", reply: NO_REPLY }]);
    vi.advanceTimersByTime(1000);
    last().open();
    expect(last().sent).toEqual([]);
  });

  it("shows an error for its command", () => {
    const { conversation, type, lastId, last } = setup();
    type("note abc");
    last().receive({ type: "error", id: lastId(), code: "too_large", message: "Too long." });
    expect(conversation.get().entries).toMatchObject([{ command: "note abc", reply: "Too long." }]);
  });

  it("shows what was heard for a result it did not type", () => {
    const { conversation, last } = setup();
    last().receive(result("v1", { heard: "Jarvis, time", reply: "Noon." }));
    expect(conversation.get().entries).toEqual([{ id: "v1", command: "Jarvis, time", reply: "Noon." }]);
  });

  it.each(["yes", "no"] as const)("answers a question with %s, once", (answer) => {
    const { conversation, ask, sent } = setup();
    ask();
    conversation.answer(answer);
    conversation.answer(answer);
    expect(sent().filter((message) => message.type === "confirm")).toMatchObject([{ confirm_id: "k1", answer }]);
    expect(conversation.get().confirm).toBeNull();
  });

  it("keeps the question when the answer can't be sent", () => {
    const { conversation, ask, last } = setup();
    ask();
    last().readyState = 2; // closing, and not yet said to be lost
    conversation.answer("yes");
    expect(conversation.get()).toMatchObject({ confirm: { id: "k1" }, notice: NOT_SENT });
  });

  it("drops the question when another command is typed", () => {
    const { conversation, ask, type } = setup();
    ask();
    type("note abc");
    expect(conversation.get().confirm).toBeNull();
  });

  it("keeps the question after a rejected clip", () => {
    const { conversation, ask, last } = setup();
    ask();
    last().receive(result("v1", { status: "rejected", reply: "Sorry, I only listen to Archit." }));
    expect(conversation.get().confirm).toMatchObject({ id: "k1" });
  });

  it("drops the question when it expires", () => {
    const { conversation, ask, last } = setup();
    ask();
    last().passTime(59_999, vi.advanceTimersByTime.bind(vi));
    expect(conversation.get().confirm).not.toBeNull();
    vi.advanceTimersByTime(1);
    expect(conversation.get().confirm).toBeNull();
  });

  it("leaves the server to decide when the phone's clock is past the expiry", () => {
    const { conversation, ask, last } = setup();
    ask("2025-12-31T23:00:00Z");
    last().passTime(PAST_ANY_EXPIRY, vi.advanceTimersByTime.bind(vi));
    expect(conversation.get().confirm).not.toBeNull();
  });
});

const PAST_ANY_EXPIRY = 120_000;

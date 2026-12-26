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
const newer = { id: "k2", expires_at: "2026-01-01T00:01:00Z" };
const asks = (question: typeof confirm) => ({ status: "confirm", reply: "Are you sure?", confirm: question });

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

describe("late replies and the question", () => {
  it("does not let a late question replace a newer one", () => {
    const { conversation, type, last } = setup();
    const first = type("one");
    const second = type("two");
    last().receive(result(second, asks(newer)));
    last().receive(result(first, asks(confirm)));
    expect(conversation.get().confirm).toEqual(newer);
  });

  it("does not bring a question back after No", () => {
    const { conversation, type, last } = setup();
    const slow = type("one");
    last().receive(result(type("launch rocket"), asks(confirm)));
    conversation.answer("no");
    last().receive(result(slow, asks(confirm)));
    expect(conversation.get().confirm).toBeNull();
  });

  it("lets the reply to a newer input clear the question", () => {
    const { conversation, type, last } = setup();
    last().receive(result(type("launch rocket"), asks(confirm)));
    last().receive(result("v1", { heard: "Jarvis, time" }));
    expect(conversation.get().confirm).toBeNull();
  });
});

import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import type { SocketEvent } from "../../api/socket";
import type { Personalities } from "./api";
import { activeOf, createPersonalities } from "./personalities";
import { PersonalityView } from "./PersonalityView";

const items = [
  { id: "a", name: "Ada", theme: "blue", voice_engine: "piper" },
  { id: "b", name: "Bea", theme: "pink", voice_engine: "kokoro" },
  { id: "c", name: "Cy", theme: "plaid", voice_engine: "piper" },
];

function setup() {
  let listener: (event: SocketEvent) => void = () => undefined;
  const server = { active: "a" };
  const api = {
    list: vi.fn((): Promise<Personalities> => Promise.resolve({ active: server.active, items })),
    setActive: vi.fn((id: string) => {
      server.active = id;
      return Promise.resolve({ active: id });
    }),
  };
  const store = createPersonalities({ subscribe: (added) => ((listener = added), () => undefined) }, api);
  const emit = (event: SocketEvent) => {
    listener(event);
  };
  return { store, api, server, emit };
}

const reply = (personality: string): SocketEvent => ({
  type: "result",
  id: "1",
  result: { status: "ok", reply: "Hi.", personality, action: null, heard: null, suggestion: null, confirm: null },
});

describe("personalities", () => {
  it("reads the list on connect and follows a reply from someone else", async () => {
    const { store, api, server, emit } = setup();
    emit({ type: "state", state: "open" });
    await vi.waitFor(() => { expect(activeOf(store.get())?.name).toBe("Ada"); });
    emit(reply("a"));
    expect(api.list).toHaveBeenCalledTimes(1);
    server.active = "b";
    emit(reply("b"));
    await vi.waitFor(() => { expect(store.get().active).toBe("b"); });
  });

  it("switches on a click, and keeps the old one with the reason when that fails", async () => {
    const { store, api, emit } = setup();
    emit({ type: "state", state: "open" });
    await vi.waitFor(() => { expect(store.get().active).toBe("a"); });
    await store.select("c");
    expect(store.get()).toMatchObject({ active: "c", busy: false, error: null });
    api.setActive.mockRejectedValueOnce(new Error("Can't reach Jarvis."));
    api.list.mockRejectedValueOnce(new Error("Can't reach Jarvis."));
    await store.select("b");
    expect(store.get()).toMatchObject({ active: "c", busy: false, error: "Can't reach Jarvis." });
  });

  it("shows a button for each, the active one pressed", () => {
    const state = { items, active: "b", busy: false, error: null };
    const page = renderToStaticMarkup(<PersonalityView state={state} onSelect={() => undefined} />);
    expect(page.match(/<button/g)).toHaveLength(3);
    expect(page).toContain('aria-pressed="true"><img src="/api/personalities/b/avatar"');
    expect(page).toContain("<span>Bea</span>");
  });
});

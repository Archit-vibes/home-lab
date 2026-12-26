import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { createLock } from "../../api/lock";
import { fakeConnection, result } from "../../test/fakeSocket";
import { listHistory, type HistoryItem } from "./api";
import { HistoryView } from "./HistoryView";
import { watchHistory, type HistoryState } from "./watch";

const item = (id: number, fields: Partial<HistoryItem> = {}): HistoryItem => ({
  id,
  heard_text: `note ${String(id)}`,
  action: "notes.add",
  result: "Noted.",
  status: "ok",
  source: "typed",
  created_at: "2026-01-01T00:00:00Z",
  ...fields,
});

const settle = () => new Promise((resolve) => setTimeout(resolve));

describe("listHistory", () => {
  it("asks for that many", async () => {
    const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ items: [item(1)] }))));
    await expect(listHistory(5, { fetch, lock: createLock() })).resolves.toEqual([item(1)]);
    expect(fetch).toHaveBeenCalledWith("/api/history?limit=5", expect.objectContaining({ method: "GET" }));
  });
});

describe("HistoryView", () => {
  it("shows time, input and result in the order given, and a status that is not ok", () => {
    const items = [item(2, { status: "error", result: "Down." }), item(1)];
    const page = renderToStaticMarkup(<HistoryView state={{ items }} />);
    expect(page.indexOf("note 2")).toBeLessThan(page.indexOf("note 1"));
    expect(page).toContain("Down.");
    expect(page).toContain("(error)");
    expect(page).not.toContain("(ok)");
    expect(page).toContain('dateTime="2026-01-01T00:00:00Z"');
  });

  it("says when words are not kept, and names an event", () => {
    const items = [item(2, { heard_text: null }), item(1, { heard_text: null, source: "event", action: "x.tick" })];
    const page = renderToStaticMarkup(<HistoryView state={{ items }} />);
    expect(page).toContain("(words not kept)");
    expect(page).toContain("Scheduled: x.tick");
  });

  it("shows a message beside the list it already has", () => {
    const page = renderToStaticMarkup(<HistoryView state={{ items: [item(1)], error: "Jarvis is busy." }} />);
    expect(page).toContain('<p role="alert">Jarvis is busy.</p>');
    expect(page).toContain("note 1");
  });

  it("covers loading, empty and failure", () => {
    expect(renderToStaticMarkup(<HistoryView state={null} />)).toContain("Loading");
    expect(renderToStaticMarkup(<HistoryView state={{ items: [] }} />)).toContain("Nothing yet.");
    expect(renderToStaticMarkup(<HistoryView state={{ error: "Down." }} />)).toBe('<p role="alert">Down.</p>');
  });
});

describe("watchHistory", () => {
  it("reads at once, after a reply and on a new connection, until stopped", async () => {
    const { socket, last } = fakeConnection();
    socket.connect();
    const load = vi.fn(() => Promise.resolve([item(1)]));
    const shown: HistoryState[] = [];
    const stop = watchHistory(socket, load, (state) => shown.push(state));
    last().open();
    last().receive(result("c1"));
    await settle();
    expect(load).toHaveBeenCalledTimes(3);
    expect(shown).toEqual([{ items: [item(1)] }]);
    stop();
    last().receive(result("c2"));
    await settle();
    expect(load).toHaveBeenCalledTimes(3);
    socket.stop();
  });

  it("keeps a list already shown, with the message, when Jarvis is busy or a read fails (TF-09)", async () => {
    const { socket, last } = fakeConnection();
    socket.connect();
    const load = vi.fn().mockResolvedValueOnce([item(1)]).mockRejectedValue(new Error("Down."));
    const shown: HistoryState[] = [];
    const stop = watchHistory(socket, load, (state) => shown.push(state));
    await settle();
    last().open();
    await settle();
    expect(shown.at(-1)).toEqual({ items: [item(1)], error: "Down." });
    last().drop(1013);
    expect(shown.at(-1)).toEqual({ items: [item(1)], error: "Jarvis is busy." });
    stop();
    socket.stop();
  });

  it("shows why a read failed", async () => {
    const { socket } = fakeConnection();
    const shown: HistoryState[] = [];
    watchHistory(
      socket,
      () => Promise.reject(new Error("Can't reach Jarvis.")),
      (state) => shown.push(state),
    );
    await settle();
    expect(shown).toEqual([{ error: "Can't reach Jarvis." }]);
  });
});

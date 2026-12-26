import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { createLock } from "../../api/lock";
import { listNotes } from "./api";
import { NotesView } from "./NotesView";

const note = (id: number, text: string) => ({ id, text, created_at: "2026-01-01T00:00:00Z" });

describe("listNotes", () => {
  it("reads the items of the notes route", async () => {
    const items = [note(2, "b"), note(1, "a")];
    const fetch = vi.fn(() => Promise.resolve(new Response(JSON.stringify({ items }))));
    await expect(listNotes({ fetch, lock: createLock() })).resolves.toEqual(items);
    expect(fetch).toHaveBeenCalledWith("/api/skills/notes/items", expect.objectContaining({ method: "GET" }));
  });
});

describe("NotesView", () => {
  it("lists every note in the order given", () => {
    const notes = [7, 6, 5, 4, 3, 2, 1].map((id) => note(id, `note ${String(id)}`));
    const page = renderToStaticMarkup(<NotesView state={{ notes }} />);
    expect(page).toContain("7 notes");
    expect(page.match(/<li>/g)).toHaveLength(7);
    expect(page.indexOf("note 7")).toBeLessThan(page.indexOf("note 1"));
  });

  it("shows HTML as text", () => {
    const page = renderToStaticMarkup(<NotesView state={{ notes: [note(1, "<script>x</script>")] }} />);
    expect(page).toContain("&lt;script&gt;x&lt;/script&gt;");
  });

  it("shows a message beside the list it already has", () => {
    const page = renderToStaticMarkup(<NotesView state={{ notes: [note(1, "kept")], error: "Jarvis is busy." }} />);
    expect(page).toContain('<p role="alert">Jarvis is busy.</p>');
    expect(page).toContain("kept");
  });

  it("covers loading, empty and failure", () => {
    expect(renderToStaticMarkup(<NotesView state={null} />)).toContain("Loading");
    expect(renderToStaticMarkup(<NotesView state={{ notes: [] }} />)).toContain("No notes yet.");
    expect(renderToStaticMarkup(<NotesView state={{ error: "Down." }} />)).toBe('<p role="alert">Down.</p>');
  });
});

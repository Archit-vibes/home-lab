import { describe, expect, it, vi } from "vitest";
import { fakeConnection } from "../../test/fakeSocket";
import type { Note } from "./api";
import type { NotesState } from "./NotesView";
import { watchNotes } from "./watch";

const note: Note = { id: 1, text: "a", created_at: "2026-01-01T00:00:00Z" };
const settle = () => new Promise((resolve) => setTimeout(resolve));

function setup(load: () => Promise<Note[]>) {
  const fake = fakeConnection();
  fake.socket.connect();
  const shown: NotesState[] = [];
  const stop = watchNotes(fake.socket, load, (state) => shown.push(state));
  return { ...fake, shown, stop };
}

describe("watchNotes", () => {
  it("reads again when the server is back", async () => {
    const load = vi.fn<() => Promise<Note[]>>().mockRejectedValueOnce(new Error("Down.")).mockResolvedValue([note]);
    const { shown, last } = setup(load);
    await settle();
    expect(shown).toEqual([{ error: "Down." }]);
    last().open();
    await settle();
    expect(shown.at(-1)).toEqual({ notes: [note] });
  });

  it("says a failure that is not an Error", async () => {
    // eslint-disable-next-line @typescript-eslint/prefer-promise-reject-errors
    const { shown } = setup(() => Promise.reject("no"));
    await settle();
    expect(shown).toEqual([{ error: "The notes could not be read." }]);
  });

  it("ignores an older read that ends late", async () => {
    let fail: (reason: Error) => void = () => undefined;
    const first = new Promise<Note[]>((_, reject) => {
      fail = reject;
    });
    const load = vi.fn<() => Promise<Note[]>>().mockReturnValueOnce(first).mockResolvedValue([note]);
    const { shown, last } = setup(load);
    last().open();
    await settle();
    fail(new Error("Down."));
    await settle();
    expect(shown).toEqual([{ notes: [note] }]);
  });

  it("shows and reads nothing after it is stopped", async () => {
    const load = vi.fn(() => Promise.resolve([note]));
    const { shown, last, stop } = setup(load);
    stop();
    last().open();
    await settle();
    expect(load).toHaveBeenCalledTimes(1);
    expect(shown).toEqual([]);
  });
});

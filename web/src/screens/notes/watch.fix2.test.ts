import { describe, expect, it, vi } from "vitest";
import { fakeConnection } from "../../test/fakeSocket";
import type { NotesState } from "./NotesView";
import { watchNotes } from "./watch";

describe("notes while Jarvis is busy (BS-34)", () => {
  it("says so, also when a read started earlier answers late, and reads again when it is back", async () => {
    vi.useFakeTimers();
    const fake = fakeConnection();
    const shown: NotesState[] = [];
    const load = vi.fn(() => Promise.resolve([]));
    fake.socket.connect();
    const stop = watchNotes(fake.socket, load, (state) => shown.push(state));
    fake.last().open();
    fake.last().drop(1013);
    await vi.advanceTimersByTimeAsync(0);
    expect(shown).toEqual([{ error: "Jarvis is busy." }]);
    await vi.advanceTimersByTimeAsync(10_000);
    fake.last().open();
    await vi.advanceTimersByTimeAsync(0);
    expect(shown.at(-1)).toEqual({ notes: [] });
    stop();
    vi.useRealTimers();
  });
});

import { describe, expect, it, vi } from "vitest";
import { createLock } from "./api/lock";
import { briefOnUnlock, type BriefingDeps } from "./briefing";

describe("briefOnUnlock", () => {
  it("shows and says the briefing after an unlock only", async () => {
    const lock = createLock();
    const post = vi.fn((path: string) =>
      Promise.resolve(path.endsWith("due") ? { text: "Good morning." } : { audio: ["QQ=="] }),
    ) as unknown as BriefingDeps["post"];
    const show = vi.fn();
    const say = vi.fn();
    briefOnUnlock({ lock, post, show, mark: () => 3, say });
    lock.set(true);
    expect(post).not.toHaveBeenCalled();
    lock.set(false);
    await vi.waitFor(() => {
      expect(say).toHaveBeenCalledWith(["data:audio/wav;base64,QQ=="], 3);
    });
    expect(show).toHaveBeenCalledWith("Good morning.");
  });
});

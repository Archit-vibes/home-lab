import { describe, expect, it } from "vitest";
import { clipSource, pickType, splitParts } from "./recorder";

describe("recorder", () => {
  it("takes webm where it can and mp4 on Safari", () => {
    expect(pickType(() => true)).toBe("audio/webm;codecs=opus");
    expect(pickType((type) => type === "audio/mp4")).toBe("audio/mp4");
    expect(pickType(() => false)).toBeNull();
  });

  it("splits a large part and keeps every byte", () => {
    const parts = splitParts(new Blob(["abcdefg"]), 3);
    expect(parts.map((part) => part.size)).toEqual([3, 3, 1]);
    expect(splitParts(new Blob([]), 3)).toEqual([]);
  });

  it("tells a phone from a laptop", () => {
    expect(clipSource("Mozilla/5.0 (iPhone; CPU iPhone OS 18_0)")).toBe("phone");
    expect(clipSource("Mozilla/5.0 (Windows NT 10.0; Win64; x64)")).toBe("laptop");
  });
});

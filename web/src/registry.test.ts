import { describe, expect, it } from "vitest";
import { collect, panels, screens, type ScreenDef } from "./registry";

const definition = (id: string, order: number): ScreenDef => ({ id, title: id, order, component: () => null });

describe("collect", () => {
  it("orders by order, then id", () => {
    const found = collect({
      "./screens/c/index.ts": { default: definition("c", 20) },
      "./screens/b/index.ts": { default: definition("b", 10) },
      "./screens/a/index.ts": { default: definition("a", 20) },
    });
    expect(found.map((item) => item.id)).toEqual(["b", "a", "c"]);
  });

  it("rejects a module without a default export", () => {
    expect(() => collect({ "./screens/x/index.ts": {} })).toThrow("./screens/x/index.ts has no default export");
  });

  it("rejects a repeated id", () => {
    const same = { default: definition("a", 1) };
    expect(() => collect({ one: same, two: same })).toThrow('two repeats the id "a"');
  });

  it("loads with whatever folders exist", () => {
    expect(Array.isArray(screens)).toBe(true);
    expect(Array.isArray(panels)).toBe(true);
  });
});
